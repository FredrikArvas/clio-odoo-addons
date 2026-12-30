"""Filmstart: tre filmer du gillar, två du inte gillar, sedan tips.

Allt gäller den inloggade; inget användar-id tas emot. Affischer för filmer
utanför katalogen hämtas genom servern, så att webbläsaren inte anropar TMDB.
"""
import logging
import re
from urllib.parse import urlencode

from odoo import http
from odoo.addons.clio_reco.lib import tmdb
from odoo.addons.clio_reco.models.reco_queue import UNWANTED, WISH
from odoo.addons.clio_reco.models.reco_starter import WANTED_DISLIKES, WANTED_LIKES
from odoo.exceptions import UserError
from odoo.http import request

from .rate import SCORES, SEARCH_MAX_LENGTH, SKIP_MAX, RecoRatePortal

_logger = logging.getLogger(__name__)

# Vad ett val på startsidan sparar.
CHOICES = {'like': 5, 'dislike': 2, 'unwanted': UNWANTED}
# Fast text: adressen får inte bestämma vad sidan säger.
PICK_FAILED = 'Det gick inte att spara valet. Försök igen eller välj en annan film.'
POSTER_NAME = re.compile(r'[A-Za-z0-9_-]{5,64}\.(jpg|png)')
MAX_ANSWERS = 30


class RecoStartPortal(http.Controller):

    @http.route('/my/reco/start', type='http', auth='user', website=True, methods=['GET'])
    def start_page(self, q='', step='', error='', **kw):
        starter = request.env['clio.reco.starter']
        liked, disliked = starter._liked_and_disliked(request.env.user)
        if step not in ('like', 'dislike'):
            if len(liked) < WANTED_LIKES:
                step = 'like'
            elif len(disliked) < WANTED_DISLIKES:
                step = 'dislike'
            else:
                return request.redirect('/my/reco/tips')
        term = (q or '').strip()[:SEARCH_MAX_LENGTH]
        found = starter._search(term) if len(term) >= 2 else None
        return request.render('clio_reco_web.portal_start', {
            'page_name': 'reco',
            'step': step,
            'search': term,
            'found': found,
            'error': PICK_FAILED if error else (found and found['error']),
            'liked': liked.sudo(),
            'disliked': disliked.sudo(),
            'wanted_likes': WANTED_LIKES,
            'wanted_dislikes': WANTED_DISLIKES,
        })

    @http.route('/my/reco/start/pick', type='http', auth='user', website=True, methods=['POST'])
    def start_pick(self, choice='', work_id='', tmdb_id='', **post):
        if choice not in CHOICES:
            return request.not_found()
        try:
            with request.env.cr.savepoint():
                work = self._work(work_id, tmdb_id)
                request.env['clio.reco.queue']._answer(
                    request.env.user, work.sudo(False), CHOICES[choice])
        except UserError:
            step = 'like' if choice == 'like' else 'dislike'
            return request.redirect(f'/my/reco/start?{urlencode({"step": step, "error": 1})}')
        return request.redirect('/my/reco/start')

    @http.route('/my/reco/tips', type='http', auth='user', website=True, methods=['GET'])
    def tips_page(self, saved='', failed='', skip='', **kw):
        skipped = RecoRatePortal._to_ids(skip)
        found = request.env['clio.reco.starter']._tips(request.env.user, skip_ids=skipped)
        return request.render('clio_reco_web.portal_tips', {
            'page_name': 'reco',
            'tips': found['tips'],
            'error': found['error'],
            'shown': ','.join(str(tip['tmdb_id']) for tip in found['tips']),
            'scores': SCORES,
            'skip': ','.join(map(str, skipped)),
            'saved_count': RecoRatePortal._to_int(saved),
            'failed_count': RecoRatePortal._to_int(failed),
        })

    @http.route('/my/reco/tips', type='http', auth='user', website=True, methods=['POST'])
    def tips_save(self, shown='', skip='', **post):
        saved, failed, passed = 0, 0, []
        for tmdb_id in RecoRatePortal._to_ids(shown)[:MAX_ANSWERS]:
            answer = RecoRatePortal._to_answer(post.get(f'answer_{tmdb_id}'))
            if answer is None:
                passed.append(tmdb_id)
                continue
            try:
                with request.env.cr.savepoint():
                    work = self._work('', str(tmdb_id))
                    request.env['clio.reco.queue']._answer(
                        request.env.user, work.sudo(False), answer)
                saved += 1
            except UserError:
                failed += 1
        # Obesvarade sparas inte: de står bara åt sidan så länge besöket varar (i adressen).
        skipped = (RecoRatePortal._to_ids(skip) + passed)[-SKIP_MAX:]
        result = {'saved': saved, 'failed': failed, 'skip': ','.join(map(str, skipped))}
        return request.redirect(f'/my/reco/tips?{urlencode(result)}')

    @http.route('/my/reco/tmdb-poster/<string:name>', type='http', auth='user', methods=['GET'])
    def tmdb_poster(self, name, **kw):
        if not POSTER_NAME.fullmatch(name):
            return request.not_found()
        try:
            content = tmdb.poster(f'/{name}', tmdb.THUMBNAIL_URL)
        except (OSError, ValueError) as error:
            _logger.info('clio_reco_web: affisch saknas: %s', type(error).__name__)
            return request.not_found()
        return request.make_response(content, headers=[
            ('Content-Type', 'image/png' if name.endswith('.png') else 'image/jpeg'),
            ('Cache-Control', 'private, max-age=86400'),
            ('X-Content-Type-Options', 'nosniff')])

    # ------------------------------------------------------------ hjälpare

    def _work(self, work_id, tmdb_id):
        """Filmen som valdes: ett verk i katalogen eller ett TMDB-id att lägga till."""
        starter = request.env['clio.reco.starter']
        if tmdb_id:
            return starter._add(RecoRatePortal._to_int(tmdb_id))
        work = request.env['clio.media.work'].sudo().browse(
            RecoRatePortal._to_int(work_id)).exists()
        if not work or work.work_type_id != starter._film_type():
            raise UserError('Filmen finns inte.')
        return work
