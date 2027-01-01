"""Betygsätta genom att klicka, egna uppgifter och personuppgiftssidan.

Alla rutter arbetar på den inloggade; inget användar-id tas emot. Urval och
svar ligger i clio.reco.queue, som anropas utan sudo(). sudo() används bara för
att läsa titlar och namn, och för att spara de två egna valen på användaren.
"""
from urllib.parse import urlencode

from odoo import http
from odoo.addons.clio_reco.models.reco_engine import WORK_TYPE_CODES
from odoo.addons.clio_reco.models.reco_queue import NOT_READ, UNWANTED, WISH
from odoo.exceptions import UserError
from odoo.http import request

DEFAULT_KIND = 'book'
SKIP_MAX = 500
PAGE_SIZE = 25
SEARCH_MAX_LENGTH = 60
MAX_NEW = 10
REMOTE_KEYS = {'book': 'isbn', 'film': 'tmdb_id'}
SCORES = (1, 2, 3, 4, 5)
POSTER_CODES = {code for codes in WORK_TYPE_CODES.values() for code in codes}


class RecoRatePortal(http.Controller):

    @http.route('/my/reco/rate', type='http', auth='user', website=True, methods=['GET'])
    def rate_page(self, kind=DEFAULT_KIND, skip='', q='', saved='', failed='',
                  view='', offset='', genre='', **kw):
        kind = self._kind(kind)
        search = (q or '').strip()[:SEARCH_MAX_LENGTH]
        skipped = self._to_ids(skip)
        queue = request.env['clio.reco.queue']
        counts = queue._counts(request.env.user, kind)
        # Utan något i smakgruppens kö vore "Min smakgrupp" en tom sida: visa hela katalogen.
        is_all = view == 'all' or (view != 'group' and not search and not counts['group_left'])
        start, total = 0, 0
        genre_id = self._to_int(genre)
        found = {'remote': [], 'error': False}
        if search:
            work_ids = queue._search_works(search, kind)
            source = 'clio.reco.book.search' if kind == 'book' else 'clio.reco.starter'
            found = request.env[source]._search(search)
        elif is_all:
            start = max(0, self._to_int(offset))
            total, work_ids = queue._catalogue(
                request.env.user, kind, start, PAGE_SIZE, genre_id)
        else:
            rows = queue._queue(request.env.user, kind, skipped)
            work_ids = [row['work_id'] for row in rows]
        return request.render('clio_reco_web.portal_rate', {
            'page_name': 'reco',
            'kind': kind,
            'has_films': self._has_films(),
            'is_all': is_all,
            'genre_id': genre_id,
            'genres': queue._genres(kind) if is_all else [],
            'offset': start,
            'total': total,
            'page_size': PAGE_SIZE,
            'counts': counts,
            'search': search,
            'skip': ','.join(map(str, skipped)),
            'cards': self._cards(work_ids, kind),
            'remote': self._remote_rows(found['remote'], kind),
            'remote_error': found['error'],
            'remote_shown': ','.join(str(row[REMOTE_KEYS[kind]]) for row in found['remote']),
            'shown': ','.join(map(str, work_ids)),
            'scores': SCORES,
            'saved_count': self._to_int(saved),
            'failed_count': self._to_int(failed),
        })

    @http.route('/my/reco/rate/save', type='http', auth='user', website=True, methods=['POST'])
    def rate_save(self, shown='', skip='', q='', kind=DEFAULT_KIND, back='', page='', view='', genre='', offset='', **post):
        saved, failed, unanswered = 0, 0, []
        is_list = view == 'all' and not q and back != 'ratings'
        following = []
        if is_list:
            # Det som stod efter den här sidan, innan svaren flyttar om listan.
            start = max(0, self._to_int(offset))
            following = self._catalogue_ids(kind, genre)[start + len(self._to_ids(shown)):]
        for work_id in self._to_ids(shown):
            answer = self._to_answer(post.get(f'answer_{work_id}'))
            if answer is None:
                unanswered.append(work_id)
            elif self._save(work_id, answer):
                saved += 1
            else:
                failed += 1
        result = {'saved': saved, 'failed': failed}
        if back == 'ratings':
            result['page'] = max(1, self._to_int(page))
            return request.redirect(f'/my/reco/ratings?{urlencode(result)}')
        result['kind'] = self._kind(kind)
        if view == 'group':
            result['view'] = 'group'
        if view == 'all':
            result['view'] = 'all'
            if self._to_int(genre):
                result['genre'] = self._to_int(genre)
        if q:
            result['q'] = q[:SEARCH_MAX_LENGTH]
        elif view == 'all':
            # Nästa sida börjar vid samma verk som stod näst på tur.
            ids = self._catalogue_ids(kind, genre)
            result['offset'] = ids.index(following[0]) if following and following[0] in ids else 0
        else:
            result['skip'] = ','.join(map(str, (self._to_ids(skip) + unanswered)[-SKIP_MAX:]))
        return request.redirect(f'/my/reco/rate?{urlencode(result)}')

    @http.route('/my/reco/book/add', type='http', auth='user', website=True, methods=['POST'])
    def book_add(self, shown='', q='', **post):
        """Svar på träffar ur Libris: boken läggs till först när någon svarar på den."""
        keys = [key for key in shown.split(',') if key][:MAX_NEW]
        books = request.env['clio.reco.book.search']
        saved, failed, _passed = self._save_new(keys, post, books._add)
        result = {'kind': 'book', 'q': q[:SEARCH_MAX_LENGTH], 'saved': saved, 'failed': failed}
        return request.redirect(f'/my/reco/rate?{urlencode(result)}')

    @http.route('/my/reco/film/add', type='http', auth='user', website=True, methods=['POST'])
    def film_add(self, shown='', q='', **post):
        """Svar på träffar hos TMDB: filmen läggs till först när någon svarar på den."""
        films = request.env['clio.reco.starter']
        saved, failed, _passed = self._save_new(
            self._to_ids(shown)[:MAX_NEW], post, films._add)
        result = {'kind': 'film', 'q': q[:SEARCH_MAX_LENGTH], 'saved': saved, 'failed': failed}
        return request.redirect(f'/my/reco/rate?{urlencode(result)}')

    @http.route('/my/reco/profile', type='http', auth='user', website=True, methods=['GET'])
    def profile_page(self, settings='', **kw):
        return request.render('clio_reco_web.portal_profile', dict(
            page_name='reco',
            user=request.env.user,
            genre_choices=self._genre_choices(),
            is_settings_saved=bool(settings),
        ))

    @http.route('/my/reco/ratings', type='http', auth='user', website=True, methods=['GET'])
    def ratings_page(self, page='', saved='', failed='', **kw):
        return request.render('clio_reco_web.portal_ratings', dict(
            self._rating_page(self._to_int(page)),
            page_name='reco',
            scores=SCORES,
            saved_count=self._to_int(saved),
            failed_count=self._to_int(failed),
        ))

    @http.route('/my/reco/profile', type='http', auth='user', website=True, methods=['POST'])
    def profile_save(self, share=None, show_twin=None, show_likes=None, **post):
        vals = {'reco_is_opted_out': not share, 'reco_show_as_twin': bool(show_twin),
                'reco_show_likes': bool(show_likes)}
        if post.get('has_genres'):
            ids = [genre.id for group, _choice, children in self._genre_choices()
                   for genre in [group] + [child for child, _child_choice in children]]
            for choice in ('like', 'avoid', 'never'):
                vals[f'reco_genre_{choice}_ids'] = [
                    (6, 0, [i for i in ids if post.get(f'genre_{i}') == choice])]
        request.env.user.sudo().write(vals)
        return request.redirect('/my/reco/profile?settings=1')

    @http.route('/my/reco/privacy', type='http', auth='public', website=True, methods=['GET'])
    def privacy_page(self, **kw):
        return request.render('clio_reco_web.portal_privacy', {'page_name': 'reco'})

    @http.route('/my/reco/poster/<int:work_id>', type='http', auth='user', methods=['GET'])
    def poster(self, work_id, **kw):
        """Affisch eller bokomslag. Portalen saknar läsrätt på verken."""
        work = request.env['clio.media.work'].sudo().browse(work_id).exists()
        if not work or work.work_type_id.code not in POSTER_CODES or not work.image_512:
            return request.not_found()
        return request.env['ir.binary']._get_image_stream_from(work, 'image_512').get_response()

    # ------------------------------------------------------------ hjälpare

    def _save_new(self, keys, post, add):
        """Spara svar på verk som kanske inte finns än. add(nyckel) ger verket.

        Returnerar (sparade, misslyckade, obesvarade nycklar).
        """
        saved, failed, passed = 0, 0, []
        for key in keys:
            answer = self._to_answer(post.get(f'answer_{key}'))
            if answer is None:
                passed.append(key)
                continue
            try:
                with request.env.cr.savepoint():
                    request.env['clio.reco.queue']._answer(
                        request.env.user, add(key).sudo(False), answer)
                saved += 1
            except UserError:
                failed += 1
        return saved, failed, passed

    @staticmethod
    def _remote_rows(rows, kind):
        """Träffar utanför katalogen, lika uppbyggda för bok och film."""
        return [{'key': row[REMOTE_KEYS[kind]], 'title': row['title'], 'year': row['year'],
                 'author': row.get('author'), 'poster_path': row.get('poster_path'),
                 'tmdb_id': row.get('tmdb_id')} for row in rows]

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

    def _catalogue_ids(self, kind, genre):
        return request.env['clio.reco.queue']._catalogue(
            request.env.user, self._kind(kind), 0, None, self._to_int(genre))[1]

    def _genre_choices(self):
        """[(grupp, val, [(genre, val)])] för den inloggade, i namnordning.

        En genre utan grupp står som egen grupp utan genrer under. Valet är
        'like', 'avoid', 'never' eller '' (inget valt).
        """
        queue = request.env['clio.reco.queue']
        user = request.env.user.sudo()
        used = queue._genres('film') | queue._genres('book')
        chosen = {genre.id: choice for choice in ('like', 'avoid', 'never')
                  for genre in user[f'reco_genre_{choice}_ids']}
        groups = (used.parent_id | used.filtered(lambda g: not g.parent_id)).sorted('name')
        return [(group, chosen.get(group.id, ''),
                 [(child, chosen.get(child.id, ''))
                  for child in (used & group.child_ids).sorted('name')])
                for group in groups]

    def _cards(self, work_ids, kind):
        """Titel, upphov och vad den inloggade redan har på varje verk."""
        own = [('user_id', '=', request.env.uid), ('work_id', 'in', work_ids)]
        context = request.env['clio.reco.queue']._context(kind)
        ratings = request.env['clio.reco.rating'].search(own + [('context_id', '=', context.id)])
        scores = {r.work_id.id: r.score for r in ratings}
        skips = request.env['clio.reco.skip'].search(own)
        skipped = set(skips.work_id.ids)
        unwanted = set(skips.filtered('is_unwanted').work_id.ids)
        statuses = {}
        for reading in request.env['clio.reco.reading'].search(own):
            statuses.setdefault(reading.work_id.id, set()).add(reading.status)
        return [{
            **work._book_extra(),
            'id': work.id,
            'title': work.name,
            'title_en': work.title_en if work.title_en != work.name else False,
            'has_poster': bool(work.image_128),
            'cover_url': work.cover_url,
            'author': work.author,
            'tmdb_url': work.tmdb_url,
            'genres': ', '.join(work.genre_ids.mapped('name')),
            'is_wished': 'to-read' in statuses.get(work.id, ()),
            'score': scores.get(work.id),
            'is_read': 'read' in statuses.get(work.id, ()),
            'is_skipped': work.id in skipped,
            'is_unwanted': work.id in unwanted,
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
        return {**work._book_extra(),
                'work_id': work.id, 'title': work.name, 'author': work.author,
                'score': rating.score, 'note': note, 'tmdb_url': work.tmdb_url,
                'genres': ', '.join(work.genre_ids.mapped('name')),
                'cover_url': work.cover_url,
                'poster_word': 'Omslag' if work.work_type_id.code == 'book' else 'Affisch',
                'has_poster': bool(work.image_128)}

    def _has_films(self):
        return bool(request.env['clio.media.work'].sudo().search_count(
            [('work_type_id.code', 'in', WORK_TYPE_CODES['film'])], limit=1))

    @staticmethod
    def _kind(value):
        return value if value in WORK_TYPE_CODES else DEFAULT_KIND

    @staticmethod
    def _to_answer(value):
        """Betyg som heltal, 'wish', 'not_read', 'unwanted' eller None (inget svar)."""
        if value in (WISH, NOT_READ, UNWANTED):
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
