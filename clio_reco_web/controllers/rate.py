"""Betygsätta genom att klicka, egna uppgifter och personuppgiftssidan.

Alla rutter arbetar på den inloggade; inget användar-id tas emot. Urval och
svar ligger i clio.reco.queue, som anropas utan sudo(). sudo() används bara för
att läsa titlar och namn, och för att spara de två egna valen på användaren.
"""
from urllib.parse import urlencode

from odoo import http
from odoo.addons.clio_reco.models.reco_engine import WORK_TYPE_CODES
from odoo.addons.clio_reco.models.reco_queue import NOT_READ, WISH
from odoo.exceptions import UserError
from odoo.http import request

DEFAULT_KIND = 'book'
SKIP_MAX = 500
PAGE_SIZE = 25
SEARCH_MAX_LENGTH = 60
SCORES = (1, 2, 3, 4, 5)


class RecoRatePortal(http.Controller):

    @http.route('/my/reco/rate', type='http', auth='user', website=True, methods=['GET'])
    def rate_page(self, kind=DEFAULT_KIND, skip='', q='', saved='', failed='',
                  view='', page='', **kw):
        kind = self._kind(kind)
        search = (q or '').strip()[:SEARCH_MAX_LENGTH]
        skipped = self._to_ids(skip)
        queue = request.env['clio.reco.queue']
        is_all = view == 'all'
        page_number, page_count = 1, 1
        if search:
            work_ids = queue._search_works(search, kind)
        elif is_all:
            page_number = max(1, self._to_int(page))
            total, work_ids = queue._catalogue(
                request.env.user, kind, (page_number - 1) * PAGE_SIZE, PAGE_SIZE)
            page_count = max(1, -(-total // PAGE_SIZE))
        else:
            rows = queue._queue(request.env.user, kind, skipped)
            work_ids = [row['work_id'] for row in rows]
        return request.render('clio_reco_web.portal_rate', {
            'page_name': 'reco',
            'kind': kind,
            'has_films': self._has_films(),
            'is_all': is_all,
            'page': page_number,
            'page_count': page_count,
            'counts': queue._counts(request.env.user, kind),
            'search': search,
            'skip': ','.join(map(str, skipped)),
            'cards': self._cards(work_ids, kind),
            'shown': ','.join(map(str, work_ids)),
            'scores': SCORES,
            'saved_count': self._to_int(saved),
            'failed_count': self._to_int(failed),
        })

    @http.route('/my/reco/rate/save', type='http', auth='user', website=True, methods=['POST'])
    def rate_save(self, shown='', skip='', q='', kind=DEFAULT_KIND, back='', page='', view='', **post):
        saved, failed, unanswered = 0, 0, []
        for work_id in self._to_ids(shown):
            answer = self._to_answer(post.get(f'answer_{work_id}'))
            if answer is None:
                unanswered.append(work_id)
            elif self._save(work_id, answer):
                saved += 1
            else:
                failed += 1
        result = {'saved': saved, 'failed': failed}
        if back == 'profile':
            result['page'] = max(1, self._to_int(page))
            return request.redirect(f'/my/reco/profile?{urlencode(result)}')
        result['kind'] = self._kind(kind)
        if view == 'all':
            result['view'] = 'all'
        if q:
            result['q'] = q[:SEARCH_MAX_LENGTH]
        elif view == 'all':
            result['page'] = max(1, self._to_int(page))
        else:
            result['skip'] = ','.join(map(str, (self._to_ids(skip) + unanswered)[-SKIP_MAX:]))
        return request.redirect(f'/my/reco/rate?{urlencode(result)}')

    @http.route('/my/reco/profile', type='http', auth='user', website=True, methods=['GET'])
    def profile_page(self, page='', saved='', failed='', settings='', **kw):
        return request.render('clio_reco_web.portal_profile', dict(
            self._rating_page(self._to_int(page)),
            page_name='reco',
            user=request.env.user,
            scores=SCORES,
            saved_count=self._to_int(saved),
            failed_count=self._to_int(failed),
            is_settings_saved=bool(settings),
        ))

    @http.route('/my/reco/profile', type='http', auth='user', website=True, methods=['POST'])
    def profile_save(self, share=None, show_twin=None, **post):
        request.env.user.sudo().write({
            'reco_is_opted_out': not share,
            'reco_show_as_twin': bool(show_twin),
        })
        return request.redirect('/my/reco/profile?settings=1')

    @http.route('/my/reco/privacy', type='http', auth='public', website=True, methods=['GET'])
    def privacy_page(self, **kw):
        return request.render('clio_reco_web.portal_privacy', {'page_name': 'reco'})

    @http.route('/my/reco/poster/<int:work_id>', type='http', auth='user', methods=['GET'])
    def poster(self, work_id, **kw):
        """Affisch för en film eller serie. Portalen saknar läsrätt på verken."""
        work = request.env['clio.media.work'].sudo().browse(work_id).exists()
        if not work or work.work_type_id.code not in WORK_TYPE_CODES['film'] or not work.image_512:
            return request.not_found()
        return request.env['ir.binary']._get_image_stream_from(work, 'image_512').get_response()

    # ------------------------------------------------------------ hjälpare

    def _save(self, work_id, answer):
        work = request.env['clio.media.work'].sudo().browse(work_id).exists()
        if not work:
            return False
        try:
            # Savepoint: ett avvisat svar får inte lämna halva ändringar kvar.
            with request.env.cr.savepoint():
                request.env['clio.reco.queue']._answer(
                    request.env.user, work.sudo(False), answer)
        except UserError:
            return False
        return True

    def _cards(self, work_ids, kind):
        """Titel, upphov och vad den inloggade redan har på varje verk."""
        own = [('user_id', '=', request.env.uid), ('work_id', 'in', work_ids)]
        context = request.env['clio.reco.queue']._context(kind)
        ratings = request.env['clio.reco.rating'].search(own + [('context_id', '=', context.id)])
        scores = {r.work_id.id: r.score for r in ratings}
        skipped = set(request.env['clio.reco.skip'].search(own).work_id.ids)
        statuses = {}
        for reading in request.env['clio.reco.reading'].search(own):
            statuses.setdefault(reading.work_id.id, set()).add(reading.status)
        return [{
            'id': work.id,
            'title': work.name,
            'title_en': work.title_en if work.title_en != work.name else False,
            'has_poster': kind == 'film' and bool(work.image_128),
            'author': work.author,
            'score': scores.get(work.id),
            'is_read': 'read' in statuses.get(work.id, ()),
            'is_skipped': work.id in skipped,
            'can_wish': not statuses.get(work.id, set()) - {'not_seen'} and work.id not in scores,
        } for work in request.env['clio.media.work'].sudo().browse(work_ids)]

    def _rating_page(self, page):
        Rating = request.env['clio.reco.rating']
        queue = request.env['clio.reco.queue']
        contexts = [queue._context(kind).id for kind in WORK_TYPE_CODES]
        domain = [('user_id', '=', request.env.uid), ('context_id', 'in', contexts)]
        total = Rating.search_count(domain)
        page_count = max(1, -(-total // PAGE_SIZE))
        page = min(max(1, page), page_count)
        ratings = Rating.search(domain, order='date desc, id desc',
                                limit=PAGE_SIZE, offset=(page - 1) * PAGE_SIZE)
        return {
            'ratings': [self._rating_row(r) for r in ratings],
            'rating_total': total,
            'page': page,
            'page_count': page_count,
        }

    def _rating_row(self, rating):
        work = rating.work_id.sudo()
        filled_by = rating.sudo().entered_by_id
        note = ''
        if rating.origin == 'import':
            note = 'importerat'
        elif filled_by and filled_by.id != request.env.uid:
            note = f'ifyllt av {filled_by.name}'
        return {'work_id': work.id, 'title': work.name, 'author': work.author,
                'score': rating.score, 'note': note}

    def _has_films(self):
        return bool(request.env['clio.media.work'].sudo().search_count(
            [('work_type_id.code', 'in', WORK_TYPE_CODES['film'])], limit=1))

    @staticmethod
    def _kind(value):
        return value if value in WORK_TYPE_CODES else DEFAULT_KIND

    @staticmethod
    def _to_answer(value):
        """Betyg som heltal, 'wish', 'not_read' eller None (inget svar)."""
        if value in (WISH, NOT_READ):
            return value
        if value in [str(score) for score in SCORES]:
            return int(value)
        return None

    @staticmethod
    def _to_int(value):
        try:
            return int(value)
        except (TypeError, ValueError):
            return 0

    @staticmethod
    def _to_ids(value):
        parts = (value or '').split(',')[-SKIP_MAX:]
        return list(dict.fromkeys(int(p) for p in parts if p.isdecimal() and len(p) < 10))
