import re
from unittest.mock import patch

from odoo.addons.clio_reco.lib import tmdb
from odoo.tests import HttpCase, tagged

PASSWORD = 'reco-start-test-pw'
PNG = (b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00'
       b'\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xcf\xc0\xf0\x1f\x00\x05\x00\x01\xff\x89\x99=\x1d'
       b'\x00\x00\x00\x00IEND\xaeB`\x82')


def _row(tmdb_id, title, votes=1000):
    return {'tmdb_id': tmdb_id, 'title': title, 'year': 1999, 'poster_path': '/abcdefgh.jpg',
            'votes': votes, 'genre_ids': []}


@tagged('post_install', '-at_install', 'clio_reco_web')
class TestRecoStartPortal(HttpCase):
    """Filmstart och filmtips, utan nät. Endast påhittade titlar."""

    def setUp(self):
        super().setUp()
        self.anna = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Anna Start', 'login': 'anna@start.test', 'password': PASSWORD,
            'group_ids': [(6, 0, self.env.ref('base.group_portal').ids)]})
        self.film_type = self.env.ref('clio_media.work_type_film')
        self.films = self.env['clio.media.work'].create([
            {'name': f'Zzpåhittad {n}', 'work_type_id': self.film_type.id, 'tmdb_id': 900000 + n,
             'tmdb_state': 'found'} for n in range(1, 7)])
        self.recommended = {900001: [_row(900006, 'Zzpåhittad 6'), _row(910000, 'Zzutanför katalogen'),
                                     _row(910001, 'Zzfå röster', votes=1)]}
        info = {'tmdb_id': 910000, 'title_en': 'Outside', 'overview': '', 'creators': '',
                'genres': [], 'votes': 1000, 'is_blocked': False, 'poster_path': ''}
        for name, value in {
                'search': lambda term, kind, key, limit=6: [_row(910000, 'Zzutanför katalogen')],
                'summary': lambda tmdb_id, kind, key: _row(tmdb_id, 'Zzutanför katalogen'),
                'recommendations': lambda tmdb_id, kind, key: self.recommended.get(tmdb_id, []),
                'lookup': lambda *args, **kw: dict(info),
                'poster': lambda *args: PNG}.items():
            patcher = patch.object(tmdb, name, side_effect=value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch.dict('os.environ', {'TMDB_API_KEY': 'testnyckel'})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.authenticate(self.anna.login, PASSWORD)

    def _post(self, url, data):
        page = self.url_open('/my/reco/start?step=like&q=Zz').text
        token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
        return self.url_open(url, data=dict(data, csrf_token=token))

    def _pick(self, choice, **data):
        return self._post('/my/reco/start/pick', dict(data, choice=choice))

    def _scores(self):
        ratings = self.env['clio.reco.rating'].search([('user_id', '=', self.anna.id)])
        return {r.work_id.name: r.score for r in ratings}

    def test_search_shows_catalogue_and_tmdb(self):
        text = self.url_open('/my/reco/start?q=Zz').text
        self.assertIn('Zzpåhittad 1', text)
        self.assertIn('Zzutanför katalogen', text)

    def test_film_search_on_rate_page_adds_from_tmdb(self):
        page = self.url_open('/my/reco/rate?kind=film&q=Zz').text
        self.assertIn('answer_910000', page)
        self.assertFalse(self.env['clio.media.work'].search([('tmdb_id', '=', 910000)]))
        response = self._post('/my/reco/film/add',
                              {'shown': '910000', 'q': 'Zz', 'answer_910000': '4'})
        self.assertEqual(self._scores(), {'Zzutanför katalogen': 4})
        self.assertNotIn('/my/reco/film/add', response.text)

    def test_tip_poster_is_a_link(self):
        self._pick('like', work_id=self.films[0].id)
        page = self.url_open('/my/reco/tips').text
        self.assertRegex(page, r'o_reco_poster[^>]*>\s*<img')

    def test_three_likes_two_dislikes_lead_to_tips(self):
        for film in self.films[:3]:
            self._pick('like', work_id=film.id)
        self.assertIn('En film du inte gillar', self.url_open('/my/reco/start').text)
        self._pick('dislike', work_id=self.films[3].id)
        response = self._pick('unwanted', work_id=self.films[4].id)
        self.assertIn('/my/reco/tips', response.url)
        self.assertEqual(sorted(self._scores().values()), [2, 5, 5, 5])
        self.assertIn('Zzpåhittad 6', response.text)
        self.assertLess(response.text.index('Zzpåhittad 6'), response.text.index('Zzutanför katalogen'))
        self.assertNotIn('Zzfå röster', response.text)

    def test_film_outside_catalogue_is_added_once(self):
        self._pick('like', tmdb_id=910000)
        self._pick('like', tmdb_id=910000)
        added = self.env['clio.media.work'].search([('tmdb_id', '=', 910000)])
        self.assertEqual(added.mapped('name'), ['Zzutanför katalogen'])
        self.assertEqual(self._scores(), {'Zzutanför katalogen': 5})

    def test_answering_a_tip_adds_the_film_and_removes_the_tip(self):
        self._pick('like', work_id=self.films[0].id)
        response = self._post('/my/reco/tips', {'shown': '910000', 'answer_910000': 'wish'})
        work = self.env['clio.media.work'].search([('tmdb_id', '=', 910000)])
        self.assertEqual(self.env['clio.reco.reading'].search(
            [('user_id', '=', self.anna.id), ('work_id', '=', work.id)]).status, 'to-read')
        self.assertNotIn('Zzutanför katalogen', response.text)

    def test_unanswered_tip_is_not_stored_but_moved_aside(self):
        self._pick('like', work_id=self.films[0].id)
        response = self._post('/my/reco/tips', {'shown': '910000', 'answer_910000': 'skip'})
        self.assertNotIn('Zzutanför katalogen', response.text)
        self.assertFalse(self.env['clio.media.work'].search([('tmdb_id', '=', 910000)]))
        self.assertFalse(self.env['clio.reco.skip'].search([('user_id', '=', self.anna.id)]))
        self.assertIn('Zzutanför katalogen', self.url_open('/my/reco/tips').text)

    def test_blocked_title_is_not_added(self):
        self.env['clio.reco.blocked'].create(
            {'name': 'Zzutanför katalogen', 'work_type_id': self.film_type.id})
        self._pick('like', tmdb_id=910000)
        self.assertFalse(self.env['clio.media.work'].search([('tmdb_id', '=', 910000)]))

    def test_unknown_choice_and_bad_poster_name_are_refused(self):
        self.assertEqual(self._pick('annat', work_id=self.films[0].id).status_code, 404)
        self.assertEqual(self.url_open('/my/reco/tmdb-poster/a..b.svg').status_code, 404)
        self.assertEqual(self.url_open('/my/reco/tmdb-poster/abcdefgh.jpg').status_code, 200)
