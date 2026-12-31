"""Smakrådgivaren i portalen.

Motorn anropas alltid som den inloggade användaren, aldrig med sudo(), så att
dess behörighetskontroll gäller. sudo() används bara för att läsa namn på
gruppmedlemmar, genrer och verkstitlar, som portalanvändare saknar läsrätt till.
"""
import logging

from odoo import fields, http
from odoo.addons.clio_reco.lib import motivation
from odoo.addons.clio_reco.models.reco_engine import WORK_TYPE_CODES
from odoo.exceptions import AccessError, UserError
from odoo.http import request

_logger = logging.getLogger(__name__)

RESULT_LIMIT = 8
MAX_READERS_WHEN_RELAXED = 1
WISHABLE_TYPE_CODES = ('book', 'film', 'series')


class RecoPortal(http.Controller):

    @http.route('/my/reco', type='http', auth='user', website=True, methods=['GET'])
    def reco_form(self, kind='book', **kw):
        return self._render(self._form_values(kind=kind))

    @http.route('/my/reco', type='http', auth='user', website=True, methods=['POST'])
    def reco_run(self, **post):
        form = request.httprequest.form
        values = self._form_values(
            person_ids=self._int_list(form.getlist('person')),
            genre_id=self._to_int(post.get('genre')),
            is_relaxed=bool(post.get('relaxed')),
            kind=post.get('kind'),
        )
        if values['members']:
            self._add_recommendations(values)
        return self._render(values)

    @http.route('/my/reco/wish', type='http', auth='user', website=True, methods=['POST'])
    def reco_wish(self, work_id=None, **post):
        work = request.env['clio.media.work'].sudo().browse(self._to_int(work_id)).exists()
        if not work or work.work_type_id.code not in WISHABLE_TYPE_CODES:
            return request.not_found()
        Reading = request.env['clio.reco.reading']
        own = [('user_id', '=', request.env.uid), ('work_id', '=', work.id)]
        if not Reading.search_count(own):
            Reading.create({
                'user_id': request.env.uid, 'work_id': work.id, 'status': 'to-read',
                'date_added': fields.Date.context_today(Reading), 'source': 'manual',
            })
        Reading.search(own + [('status', '=', 'not_seen')]).write({'status': 'to-read'})
        request.env['clio.reco.skip'].search(own).unlink()
        kind = 'book' if work.work_type_id.code == 'book' else 'film'
        return request.redirect(f'/my/reco?kind={kind}&wished=1')

    # ------------------------------------------------------------ hjälpare

    def _members(self):
        """Personer i mina smakgrupper, jag själv först. Tom om jag saknar grupp.

        Smalare än motorns regel: den släpper även in personer utanför gruppen
        som gett samtycke, men dem listar portalen inte.
        """
        me = request.env.user
        groups = request.env['clio.reco.group'].sudo().search([('member_ids', 'in', me.ids)])
        others = groups.member_ids.filtered(
            lambda u: u.active and not u.reco_is_machine and not u.reco_is_opted_out
            and u.id != me.id)
        if not groups:
            return []
        return [me.sudo()] + list(others.sorted('name'))

    def _form_values(self, person_ids=None, genre_id=0, is_relaxed=False, kind='book'):
        kind = kind if kind in WORK_TYPE_CODES else 'book'
        members = self._members()
        allowed = {m.id for m in members}
        # Jag ingår alltid; okända id:n (manipulerat formulär) släpps.
        selected = (set(person_ids or []) & allowed) | {request.env.uid}
        # Filmer och serier saknar genrer än: genrevalet gäller bara böcker.
        genres = request.env['clio.media.genre'].sudo().search(
            [] if kind == 'book' else [('id', '=', 0)], order='name')
        has_films = bool(request.env['clio.media.work'].sudo().search_count(
            [('work_type_id.code', 'in', WORK_TYPE_CODES['film'])], limit=1))
        return {
            'kind': kind,
            'has_films': has_films,
            'page_name': 'reco',
            'members': members,
            'selected': selected,
            'genres': genres,
            'genre_id': genre_id if genre_id in genres.ids else 0,
            'is_relaxed': is_relaxed,
            'recommendations': None,
            'error': None,
            'is_wished_saved': bool(request.params.get('wished')),
        }

    def _add_recommendations(self, values):
        persons = request.env['res.users'].browse(sorted(values['selected']))
        genres = request.env['clio.media.genre'].sudo().browse(
            [values['genre_id']] if values['genre_id'] else [])
        try:
            result = request.env['clio.reco.engine'].recommend(
                persons, kind=values['kind'], genres=genres,
                unread_mode='few' if values['is_relaxed'] else 'none',
                max_readers=MAX_READERS_WHEN_RELAXED, limit=RESULT_LIMIT)
        except (AccessError, UserError) as exc:
            _logger.warning('clio_reco_web: körning nekad för uid %s: %s', request.env.uid, exc)
            values['error'] = str(exc)
            return
        values['recommendations'] = self._with_motivations(result['recommendations'], len(persons))

    def _with_motivations(self, recs, person_count):
        """Titel, upphov och motivering. Återanvänder wizardens LLM-väg och mall."""
        advisor = request.env['clio.reco.advisor'].sudo().new({'use_llm': True})
        recs = advisor._enrich(recs)
        works = request.env['clio.media.work'].sudo().browse([r['work_id'] for r in recs])
        for rec, work in zip(recs, works):
            rec['title_en'] = work.title_en if work.title_en != work.name else False
            rec['tmdb_url'] = work.tmdb_url
            rec['has_poster'] = bool(work.image_128)
            rec['cover_url'] = work.cover_url
            rec.update(work._book_extra())
        texts, _source = advisor._motivations(recs, person_count)
        for rec in recs:
            rec['motivation'] = texts.get(rec['work_id']) or motivation.template_text(rec)
        return recs

    def _render(self, values):
        return request.render('clio_reco_web.portal_reco', values)

    @staticmethod
    def _to_int(value):
        try:
            return int(value)
        except (TypeError, ValueError):
            return 0

    def _int_list(self, values):
        return [n for n in (self._to_int(v) for v in values) if n > 0]
