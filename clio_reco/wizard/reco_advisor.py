import base64
import html
import logging
import os

import requests

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from ..lib import motivation

_logger = logging.getLogger(__name__)

ANTHROPIC_URL = 'https://api.anthropic.com/v1/messages'
ANTHROPIC_VERSION = '2023-06-01'
LLM_TIMEOUT_SECONDS = 30
LLM_MAX_TOKENS = 1500


class RecoAdvisor(models.TransientModel):
    _name = 'clio.reco.advisor'
    _description = 'Smakrådgivare'

    person_ids = fields.Many2many('res.users', string='Personer', required=True,
                                  domain=[('reco_is_machine', '=', False)])
    kind = fields.Selection([('book', 'Bok'), ('film', 'Film/serie')], default='book',
                            required=True, string='Typ')
    genre_ids = fields.Many2many('clio.media.genre', string='Genre',
                                 help='Tomt = alla genrer.')
    unread_mode = fields.Selection(
        [('none', 'Ingen i gruppen har läst'), ('few', 'Enstaka får ha läst')],
        default='none', required=True, string='Läst-reglage')
    max_readers = fields.Integer(default=1, string='Max antal som läst',
                                 help='Gäller när enstaka får ha läst.')
    context_ids = fields.Many2many('clio.reco.context', string='Sammanhang',
                                   domain=[('is_sensitive', '=', False), ('state', '=', 'approved')],
                                   help='Tomt = Bokbetyg resp. Filmbetyg.')
    limit = fields.Integer(default=8, string='Antal förslag')
    use_llm = fields.Boolean(default=True, string='Motivering med AI',
                             help='Skickar bara titel, genre och siffror — inga namn.')
    state = fields.Selection([('draft', 'Val'), ('done', 'Resultat')], default='draft')
    line_ids = fields.One2many('clio.reco.advisor.line', 'advisor_id', string='Förslag')
    summary = fields.Text(string='Sammanfattning', readonly=True)
    motivation_source = fields.Char(string='Motivering från', readonly=True)

    @api.constrains('limit')
    def _check_limit(self):
        for rec in self:
            if not 1 <= rec.limit <= 20:
                raise ValidationError('Antal förslag ska vara mellan 1 och 20.')

    def action_run(self):
        self.ensure_one()
        result = self.env['clio.reco.engine'].recommend(
            self.person_ids, kind=self.kind, genres=self.genre_ids,
            unread_mode=self.unread_mode, max_readers=self.max_readers,
            contexts=self.context_ids or None, limit=self.limit,
        )
        recs = self._enrich(result['recommendations'])
        texts, source = self._motivations(recs, len(self.person_ids))
        self.line_ids.unlink()
        self.write({
            'state': 'done',
            'summary': self._summary_text(result),
            'motivation_source': source,
            'line_ids': [(0, 0, self._line_vals(i, rec, texts)) for i, rec in enumerate(recs, 1)],
        })
        return self._reopen()

    def action_back(self):
        self.ensure_one()
        self.write({'state': 'draft'})
        return self._reopen()

    def action_export_html(self):
        self.ensure_one()
        content = self._html_export().encode('utf-8')
        attachment = self.env['ir.attachment'].create({
            'name': 'smakradgivare.html',
            'datas': base64.b64encode(content),
            'mimetype': 'text/html',
            'res_model': self._name,
            'res_id': self.id,
        })
        return {'type': 'ir.actions.act_url',
                'url': f'/web/content/{attachment.id}?download=true', 'target': 'self'}

    # ------------------------------------------------------------ hjälpare

    def _reopen(self):
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
                'view_mode': 'form', 'target': 'new', 'name': 'Smakrådgivare'}

    def _enrich(self, recs):
        works = self.env['clio.media.work'].sudo().browse([r['work_id'] for r in recs])
        by_id = {w.id: w for w in works}
        for rec in recs:
            work = by_id[rec['work_id']]
            rec.update(title=work.name, author=work.author or '', genres=work.genre_ids.mapped('name'))
        return recs

    def _line_vals(self, position, rec, texts):
        return {
            'sequence': position,
            'work_id': rec['work_id'],
            'score': rec['score'],
            'liker_count': rec['liker_count'],
            'twin_avg': rec['twin_avg'],
            'mean_overlap': rec['mean_overlap'],
            'confidence': rec['confidence'],
            'read_in_group': rec['read_in_group'],
            'is_wished': bool(rec['wished_in_group']),
            'twin_names': ', '.join(rec['twin_names']) or False,
            'motivation': texts.get(rec['work_id']) or motivation.template_text(rec),
        }

    def _summary_text(self, result):
        stats = result['stats']
        if not result['recommendations']:
            return (f"Inga förslag. Jämförbara personer: {stats['comparable']}, "
                    f"smaktvillingar: {stats['twins']}, kandidater: {stats['candidates']}. "
                    'För lite gemensamt underlag — prova fler personer, annan genre eller '
                    '"enstaka får ha läst".')
        twins = ', '.join(
            f"{t['name'] or 'anonym'} (likhet {t['similarity']:.2f}, {t['overlap']} gemensamma)"
            for t in result['twins'])
        return (f"{stats['twins']} smaktvillingar av {stats['comparable']} jämförbara: {twins}. "
                f"{stats['candidates']} kandidatverk prövades.")

    # ------------------------------------------------------------ LLM

    def _motivations(self, recs, person_count):
        if not recs or not self.use_llm:
            return {}, 'mall'
        config = self.env['ir.config_parameter'].sudo()
        if config.get_param('clio_reco.llm_enabled', 'True') in ('False', '0', ''):
            return {}, 'mall (AI avstängt)'
        model = config.get_param('clio_reco.llm_model')
        api_key = os.environ.get(config.get_param('clio_reco.llm_api_key_env', 'ANTHROPIC_API_KEY'))
        if not model or not api_key:
            return {}, 'mall (AI saknar modell eller nyckel)'
        try:
            texts = self._call_llm(model, api_key, recs, person_count)
        except requests.Timeout:
            _logger.warning('clio_reco: LLM-timeout, använder mall')
            return {}, 'mall (AI-timeout)'
        except requests.RequestException as exc:
            status = getattr(exc.response, 'status_code', None)
            _logger.warning('clio_reco: LLM-fel %s (status %s), använder mall', type(exc).__name__, status)
            return {}, f'mall (AI-fel {status or type(exc).__name__})'
        return texts, f'AI ({model})' if texts else 'mall (ogiltigt AI-svar)'

    def _call_llm(self, model, api_key, recs, person_count):
        response = requests.post(
            ANTHROPIC_URL,
            headers={'x-api-key': api_key, 'anthropic-version': ANTHROPIC_VERSION,
                     'content-type': 'application/json'},
            json={
                'model': model,
                'max_tokens': LLM_MAX_TOKENS,
                'system': motivation.SYSTEM_PROMPT,
                'messages': [{'role': 'user',
                              'content': motivation.build_user_prompt(recs, person_count)}],
            },
            timeout=LLM_TIMEOUT_SECONDS,
        )
        if response.status_code == 429:
            _logger.warning('clio_reco: LLM rate limit (429), använder mall')
            return {}
        response.raise_for_status()
        data = response.json()
        usage = data.get('usage') or {}
        _logger.info('clio_reco: LLM %s tokens in=%s ut=%s', model,
                     usage.get('input_tokens'), usage.get('output_tokens'))
        text = ''.join(block.get('text', '') for block in data.get('content', [])
                       if block.get('type') == 'text')
        return motivation.parse_llm_response(text, {r['work_id'] for r in recs})

    # ------------------------------------------------------------ export

    def _html_export(self):
        esc = html.escape

        def average(line):
            return f' · snitt {line.twin_avg:.1f}' if line.twin_avg else ''

        rows = ''.join(
            f"<li><h3>{esc(line.work_id.name)}"
            f"{' — ' + esc(line.work_id.author) if line.work_id.author else ''}</h3>"
            f"<p>{esc(line.motivation or '')}</p>"
            f"<p class='meta'>{line.liker_count} tvillingar{average(line)} · "
            f"konfidens {esc(dict(line._fields['confidence'].selection).get(line.confidence, ''))}</p></li>"
            for line in self.line_ids.sorted('sequence'))
        genres = ', '.join(self.genre_ids.mapped('name')) or 'alla genrer'
        return (
            "<!DOCTYPE html><html lang='sv'><head><meta charset='utf-8'>"
            "<title>Smakrådgivaren</title><style>body{font-family:sans-serif;max-width:720px;"
            "margin:2em auto;color:#222}h3{margin-bottom:.2em}.meta{color:#777;font-size:.9em}"
            "</style></head><body>"
            f"<h1>Förslag till nästa {'bok' if self.kind == 'book' else 'film/serie'}</h1>"
            f"<p>{len(self.person_ids)} personer · {esc(genres)}</p><ol>{rows}</ol></body></html>"
        )


class RecoAdvisorLine(models.TransientModel):
    _name = 'clio.reco.advisor.line'
    _description = 'Smakrådgivare — förslag'
    _order = 'sequence'

    advisor_id = fields.Many2one('clio.reco.advisor', required=True, ondelete='cascade')
    sequence = fields.Integer(string='#')
    work_id = fields.Many2one('clio.media.work', string='Verk', readonly=True)
    author = fields.Char(related='work_id.author', string='Upphov')
    score = fields.Float(digits=(6, 3), string='Poäng', readonly=True)
    liker_count = fields.Integer(string='Tvillingar som gillat', readonly=True)
    twin_avg = fields.Float(digits=(3, 1), string='Tvillingars snitt', readonly=True)
    mean_overlap = fields.Float(digits=(5, 1), string='Gemensamma verk (snitt)', readonly=True)
    confidence = fields.Selection([('high', 'Hög'), ('medium', 'Medel'), ('low', 'Låg')],
                                  string='Konfidens', readonly=True)
    read_in_group = fields.Integer(string='Läst i gruppen', readonly=True)
    is_wished = fields.Boolean(string='På vill-läsa-lista', readonly=True)
    twin_names = fields.Char(string='Tvillingar (med tillåtelse)', readonly=True)
    motivation = fields.Text(string='Motivering', readonly=True)
