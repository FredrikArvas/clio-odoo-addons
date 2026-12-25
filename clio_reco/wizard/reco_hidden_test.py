"""Gömt-bok-testet: användaren ser om motorn hittar en bok hen redan gillar."""
from odoo import api, fields, models
from odoo.exceptions import UserError

from ..lib import hidden_test

TOP_N = 8          # samma längd som rådgivarens standardlista
MAX_TEST_ALL = 200  # tak så att körningen inte löper ut i webbklienten

MISS_TEXT = {
    hidden_test.MISS_NO_TWINS: 'Du har ingen smaktvilling än — betygsätt fler.',
    hidden_test.MISS_UNREAD: 'Ingen smaktvilling har läst/sett den, så den kunde inte hittas.',
    hidden_test.MISS_NOT_LIKED: 'Smaktvillingarna som läst/sett den gillade den inte.',
}


class RecoHiddenTest(models.TransientModel):
    _name = 'clio.reco.hidden.test'
    _description = 'Smakrådgivare — gömt-bok-test'

    kind = fields.Selection([('book', 'Bok'), ('film', 'Film/serie')], default='book',
                            required=True, string='Typ')
    allowed_work_ids = fields.Many2many('clio.media.work', compute='_compute_allowed_work_ids')
    work_id = fields.Many2one('clio.media.work', string='Något du gillar',
                              domain="[('id', 'in', allowed_work_ids)]")
    state = fields.Selection([('draft', 'Val'), ('done', 'Resultat')], default='draft')
    line_ids = fields.One2many('clio.reco.hidden.test.line', 'test_id', string='Resultat')
    summary = fields.Text(string='Sammanfattning', readonly=True)

    @api.depends('kind')
    @api.depends_context('uid')
    def _compute_allowed_work_ids(self):
        engine = self.env['clio.reco.engine']
        for rec in self:
            rec.allowed_work_ids = [(6, 0, engine.liked_work_ids(rec.kind))]

    def action_test_one(self):
        self.ensure_one()
        if not self.work_id:
            raise UserError('Välj något du gillar först.')
        return self._run(self.work_id.ids)

    def action_test_all(self):
        self.ensure_one()
        work_ids = self.allowed_work_ids.ids
        if not work_ids:
            raise UserError('Du har inga gillade verk att testa än.')
        return self._run(work_ids[:MAX_TEST_ALL], skipped=max(0, len(work_ids) - MAX_TEST_ALL))

    def action_back(self):
        self.ensure_one()
        self.write({'state': 'draft'})
        return self._reopen()

    def _run(self, work_ids, skipped=0):
        results = self.env['clio.reco.engine'].hidden_test(work_ids, kind=self.kind)
        results.sort(key=lambda r: (r['position'] is None, r['position'] or 0, r['work_id']))
        self.line_ids.unlink()
        self.write({
            'state': 'done',
            'summary': self._summary_text(results, skipped),
            'line_ids': [(0, 0, self._line_vals(r)) for r in results],
        })
        return self._reopen()

    def _reopen(self):
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
                'view_mode': 'form', 'target': 'new', 'name': 'Testa rådgivaren'}

    @staticmethod
    def _line_vals(result):
        position = result['position']
        if position:
            verdict = f"Plats {position} av {result['ranked']}."
        else:
            verdict = MISS_TEXT[result['miss_reason']]
        return {
            'work_id': result['work_id'],
            'position': position or 0,
            'popularity_position': result['popularity_position'] or 0,
            'liker_count': result['liker_count'],
            'is_top': bool(position) and position <= TOP_N,
            'verdict': verdict,
        }

    @staticmethod
    def _summary_text(results, skipped):
        total = len(results)
        top = sum(1 for r in results if r['position'] and r['position'] <= TOP_N)
        popular = sum(1 for r in results
                      if r['popularity_position'] and r['popularity_position'] <= TOP_N)
        unfindable = sum(1 for r in results if not r['position'])
        text = (f'Rådgivaren hittade {top} av {total} bland de {TOP_N} första.\n'
                f'En ren "mest gillad"-lista hittade {popular} av {total}.\n'
                f'{unfindable} av {total} kunde rådgivaren inte placera alls.')
        if total < 10:
            text += '\nFå försök säger lite — en enstaka träff kan vara tur.'
        if skipped:
            text += f'\n{skipped} verk testades inte (tak {MAX_TEST_ALL} per körning).'
        return text


class RecoHiddenTestLine(models.TransientModel):
    _name = 'clio.reco.hidden.test.line'
    _description = 'Smakrådgivare — gömt-bok-test, rad'

    test_id = fields.Many2one('clio.reco.hidden.test', required=True, ondelete='cascade')
    work_id = fields.Many2one('clio.media.work', string='Gömt verk', readonly=True)
    position = fields.Integer(string='Plats', readonly=True, help='0 = inte hittad.')
    popularity_position = fields.Integer(string='Plats i "mest gillad"', readonly=True,
                                         help='0 = inte hittad.')
    liker_count = fields.Integer(string='Tvillingar som gillat', readonly=True)
    is_top = fields.Boolean(string='Bland de första', readonly=True)
    verdict = fields.Char(string='Utfall', readonly=True)
