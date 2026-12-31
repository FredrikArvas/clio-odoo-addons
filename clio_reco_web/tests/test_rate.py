import re

from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, tagged

PASSWORD = 'reco-rate-test-pw'
PIXEL = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGP4z8DwHwAFAAH/iZk9HQAAAABJRU5ErkJggg=='


@tagged('post_install', '-at_install', 'clio_reco_web')
class TestRecoRatePortal(HttpCase):

    def setUp(self):
        super().setUp()
        env = self.env

        def user(key, name):
            return env['res.users'].with_context(no_reset_password=True).create({
                'name': name, 'login': f'{key}@rate.test', 'password': PASSWORD,
                'group_ids': [(6, 0, env.ref('base.group_portal').ids)]})

        self.anna = user('anna', 'Anna Klick')
        self.bo = user('bo', 'Bo Klick')
        env['clio.reco.group'].create(
            {'name': 'Klickfamilj', 'member_ids': [(6, 0, (self.anna | self.bo).ids)]})
        book = env.ref('clio_media.work_type_book')
        self.first, self.second = env['clio.media.work'].create(
            [{'name': f'Klickbok {n}', 'work_type_id': book.id} for n in ('ett', 'två')])
        for work in (self.first, self.second):
            env['clio.reco.reading'].create(
                {'user_id': self.anna.id, 'work_id': work.id, 'status': 'read'})

    def _login(self, user):
        self.authenticate(user.login, PASSWORD)

    def _csrf(self):
        text = self.url_open('/my/reco/profile').text
        return re.search(r'name="csrf_token" value="([^"]+)"', text).group(1)

    def _post(self, url, **data):
        return self.url_open(url, data=dict(data, csrf_token=self._csrf()))

    def _rating(self, user):
        return self.env['clio.reco.rating'].search([('user_id', '=', user.id)])

    def test_anonymous_is_sent_to_login(self):
        for url in ('/my/reco/rate', '/my/reco/profile'):
            self.assertIn('/web/login', self.url_open(url).url)

    def test_privacy_is_public_without_member_tabs(self):
        response = self.url_open('/my/reco/privacy')
        self.assertNotIn('/web/login', response.url)
        self.assertIn('Arvas International AB', response.text)
        self.assertNotIn('href="/my/reco/rate"', response.text)

    def test_empty_group_queue_opens_the_whole_catalogue(self):
        self._login(self.bo)
        self.env['clio.reco.reading'].search([]).unlink()
        active = r'class="nav-link active">%s</a>'
        self.assertRegex(self.url_open('/my/reco/rate').text, active % 'Alla')
        self.assertRegex(self.url_open('/my/reco/rate?view=group').text, active % 'Min smakgrupp')

    def test_queue_with_rows_opens_the_group_tab(self):
        self._login(self.anna)
        self.assertRegex(self.url_open('/my/reco/rate').text,
                         r'class="nav-link active">Min smakgrupp</a>')

    def test_book_text_and_shop_link_are_shown(self):
        self.first.write({
            'description': '<p>Om en lång resa.</p><img src="https://spion.example/p.gif"/>',
            'shop_url': 'https://bokhandel.example/bok-ett', 'shop_name': 'Provhandeln'})
        self._login(self.anna)
        for url in ('/my/reco/rate', '/my/reco/ratings'):
            if url.endswith('ratings'):
                self._post('/my/reco/rate/save', shown=str(self.first.id), kind='book',
                           **{f'answer_{self.first.id}': '4'})
            text = self.url_open(url).text
            self.assertIn('Om en lång resa.', text)
            self.assertIn('href="https://bokhandel.example/bok-ett"', text)
            self.assertIn('rel="sponsored noopener noreferrer"', text)
            self.assertIn('Reklamlänk', text)
            self.assertNotIn('spion.example/p.gif"', text)

    def test_book_without_link_has_no_ad_mark(self):
        self._login(self.anna)
        text = self.url_open('/my/reco/rate').text
        self.assertNotIn('o_reco_shop', text)
        self.assertNotIn('o_reco_blurb', text)

    def test_shop_link_must_be_https(self):
        with self.assertRaises(ValidationError):
            self.first.shop_url = 'javascript:alert(1)'

    def test_no_score_is_preselected(self):
        self._login(self.anna)
        text = self.url_open('/my/reco/rate').text
        self.assertIn('Klickbok ett', text)
        # Bara "Inte nu" är förvalt: det sparar ingenting.
        self.assertEqual(set(re.findall(r'class="btn-check"[^>]*value="(\w+)"[^>]*checked', text)),
                         {'skip'})

    def test_save_rates_own_and_skips_the_rest(self):
        self._login(self.anna)
        response = self._post(
            '/my/reco/rate/save', shown=f'{self.first.id},{self.second.id}', kind='book',
            user_id=str(self.bo.id), **{f'answer_{self.first.id}': '4'})
        rating = self._rating(self.anna)
        self.assertEqual((rating.work_id, rating.score, rating.entered_by_id),
                         (self.first, 4, self.anna))
        self.assertFalse(self._rating(self.bo))
        self.assertIn(f'skip={self.second.id}', response.url)

    def test_rejected_and_bogus_answers_change_nothing(self):
        self._login(self.anna)
        url = '/my/reco/rate/save'
        self._post(url, shown=str(self.first.id), **{f'answer_{self.first.id}': '9'})
        self.assertFalse(self._rating(self.anna))
        self._post(url, shown=str(self.first.id), **{f'answer_{self.first.id}': '2'})
        response = self._post(url, shown=str(self.first.id),
                              **{f'answer_{self.first.id}': 'not_read'})
        self.assertIn('failed=1', response.url)
        self.assertEqual(self._rating(self.anna).score, 2)

    def test_search_shows_hits(self):
        self._login(self.bo)
        text = self.url_open('/my/reco/rate?q=Klickbok').text
        self.assertIn('Klickbok ett', text)
        self.assertIn('Vill läsa', text)

    def test_profile_saves_own_choices(self):
        self._login(self.anna)
        self._post('/my/reco/profile', show_twin='1')
        self.assertEqual((self.anna.reco_is_opted_out, self.anna.reco_show_as_twin), (True, True))
        self._post('/my/reco/profile', share='1')
        self.assertEqual((self.anna.reco_is_opted_out, self.anna.reco_show_as_twin), (False, False))
        self.assertFalse(self.bo.reco_show_as_twin)

    def test_profile_lists_only_own_ratings(self):
        context = self.env.ref('clio_reco.context_bokbetyg')
        self.env['clio.reco.rating'].create([
            {'user_id': self.anna.id, 'work_id': self.first.id, 'context_id': context.id,
             'score': 3},
            {'user_id': self.bo.id, 'work_id': self.second.id, 'context_id': context.id,
             'score': 3}])
        self._login(self.anna)
        text = self.url_open('/my/reco/ratings').text
        self.assertIn('Klickbok ett', text)
        self.assertNotIn('Klickbok två', text)

    def test_opted_out_member_is_not_listed(self):
        self.bo.reco_is_opted_out = True
        self._login(self.anna)
        self.assertNotIn('Bo Klick', self.url_open('/my/reco').text)

    def test_privacy_names_controller(self):
        self._login(self.anna)
        self.assertIn('Arvas International AB', self.url_open('/my/reco/privacy').text)

    def test_all_tab_lists_rated_works_and_counts(self):
        self.env['clio.reco.rating'].create(
            {'user_id': self.anna.id, 'work_id': self.first.id, 'score': 3,
             'context_id': self.env.ref('clio_reco.context_bokbetyg').id})
        queue = self.env['clio.reco.queue']
        counts = queue._counts(self.anna, 'book')
        self.assertEqual((counts['rated'], counts['group_left']), (1, 1))
        total, ids = queue._catalogue(self.anna, 'book', 0, 10000)
        self.assertEqual(total, len(ids))
        self.assertLess(ids.index(self.second.id), ids.index(self.first.id))
        self.assertEqual(counts['all_left'], total - 1)
        self._login(self.anna)
        text = self.url_open('/my/reco/rate?view=all').text
        self.assertIn('Min smakgrupp', text)
        self.assertIn('Betygsatta: 1', text)

    def test_save_in_all_tab_stays_there(self):
        self._login(self.anna)
        response = self._post(
            '/my/reco/rate/save', shown=str(self.first.id), view='all', offset='0',
            **{f'answer_{self.first.id}': '5'})
        self.assertIn('view=all', response.url)
        self.assertEqual(self._rating(self.anna).score, 5)

    def test_catalogue_puts_likely_seen_first_and_filters_genre(self):
        film = self.env.ref('clio_media.work_type_film')
        genre = self.env['clio.media.genre'].create({'name': 'Klickgenre'})
        few, many = self.env['clio.media.work'].create([
            {'name': 'Klickfilm A', 'work_type_id': film.id, 'tmdb_votes': 5},
            {'name': 'Klickfilm B', 'work_type_id': film.id, 'tmdb_votes': 500,
             'genre_ids': [(6, 0, genre.ids)]}])
        queue = self.env['clio.reco.queue']
        ids = queue._catalogue(self.anna, 'film', 0, 10000)[1]
        self.assertLess(ids.index(many.id), ids.index(few.id))
        self.assertEqual(queue._catalogue(self.anna, 'film', 0, 25, genre.id), (1, many.ids))
        self._login(self.anna)
        text = self.url_open(f'/my/reco/rate?kind=film&view=all&genre={genre.id}').text
        self.assertIn('Klickfilm B', text)
        self.assertNotIn('Klickfilm A', text)

    def test_genre_choices_are_saved_and_sink_in_catalogue(self):
        film = self.env.ref('clio_media.work_type_film')
        horror, action = self.env['clio.media.genre'].create(
            [{'name': 'Klickskräck'}, {'name': 'Klickaction'}])
        works = self.env['clio.media.work'].create([
            {'name': f'Klickfilm {name}', 'work_type_id': film.id, 'tmdb_votes': votes,
             'genre_ids': [(6, 0, genre.ids)]}
            for name, votes, genre in (('skräck', 900, horror), ('action', 800, action),
                                       ('annan', 1, horror.browse()))])
        self._login(self.anna)
        self._post('/my/reco/profile', share='1', has_genres='1',
                   **{f'genre_{horror.id}': 'never', f'genre_{action.id}': 'avoid'})
        self.assertEqual((self.anna.reco_genre_never_ids, self.anna.reco_genre_avoid_ids),
                         (horror, action))
        ids = self.env['clio.reco.queue']._catalogue(self.anna, 'film', 0, 10000)[1]
        order = [ids.index(works[i].id) for i in (2, 1, 0)]
        self.assertEqual(order, sorted(order))

    def test_group_choice_covers_genres_unless_chosen_separately(self):
        genres = self.env['clio.media.genre']
        group = genres.create({'name': 'Klickgrupp'})
        liked, inherited = genres.create([
            {'name': 'Klickgillad', 'parent_id': group.id},
            {'name': 'Klickärvd', 'parent_id': group.id}])
        film = self.env.ref('clio_media.work_type_film')
        self.env['clio.media.work'].create([
            {'name': f'Klickfilm {genre.name}', 'work_type_id': film.id,
             'genre_ids': [(6, 0, genre.ids)]} for genre in (liked, inherited)])
        self._login(self.anna)
        self._post('/my/reco/profile', share='1', has_genres='1',
                   **{f'genre_{group.id}': 'never', f'genre_{liked.id}': 'like'})
        self.assertEqual(self.anna._reco_genres('never'), group | inherited)
        self.assertEqual(self.anna._reco_genres('like'), liked)
        self.assertIn('Klickärvd', self.url_open('/my/reco/profile').text)
        ids = self.env['clio.reco.queue']._catalogue(self.anna, 'film', 0, 25, group.id)[1]
        self.assertEqual(len(ids), 2)

    def test_save_in_all_tab_moves_to_next_page(self):
        self.env['clio.media.work'].create(
            {'name': 'Klickbok tre', 'work_type_id': self.env.ref('clio_media.work_type_book').id})
        self._login(self.anna)
        queue = self.env['clio.reco.queue']
        before = queue._catalogue(self.anna, 'book', 0, None)[1]
        shown = before[:2]
        response = self._post(
            '/my/reco/rate/save', shown=','.join(map(str, shown)), view='all', offset='0',
            **{f'answer_{shown[0]}': 'not_read'})
        after = queue._catalogue(self.anna, 'book', 0, None)[1]
        self.assertIn(f'offset={after.index(before[2])}', response.url)

    def test_card_shows_genre_and_tmdb_link(self):
        genre = self.env['clio.media.genre'].create({'name': 'Klickgenre'})
        self.env['clio.media.work'].create(
            {'name': 'Klickfilm länk', 'work_type_id': self.env.ref('clio_media.work_type_film').id,
             'tmdb_id': 7, 'genre_ids': [(6, 0, genre.ids)]})
        self._login(self.anna)
        text = self.url_open('/my/reco/rate?q=Klickfilm&kind=film').text
        self.assertIn('https://www.themoviedb.org/movie/7', text)
        self.assertIn('Klickgenre', text)

    def test_book_cover_on_card_and_in_ratings(self):
        self._login(self.anna)
        text = self.url_open('/my/reco/rate?q=Klickbok ett').text
        self.assertNotIn('/my/reco/poster/', text)
        self.assertNotIn('openlibrary.org', text)
        self.first.write({'image_1920': PIXEL, 'cover_isbn': '9789100000001'})
        self.env['clio.reco.rating'].create(
            {'user_id': self.anna.id, 'work_id': self.first.id, 'score': 4,
             'context_id': self.env.ref('clio_reco.context_bokbetyg').id})
        for url in ('/my/reco/rate?q=Klickbok ett', '/my/reco/ratings'):
            text = self.url_open(url).text
            self.assertIn(f'/my/reco/poster/{self.first.id}', text)
            self.assertIn('Omslag: Klickbok ett', text)
            self.assertIn('https://openlibrary.org/isbn/9789100000001', text)
            self.assertIn('Bokomslag kommer från', text)
        response = self.url_open(f'/my/reco/poster/{self.first.id}')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers['Content-Type'].startswith('image/'))

    def test_own_cover_is_shown_without_source(self):
        self.first.image_1920 = PIXEL
        self._login(self.anna)
        text = self.url_open('/my/reco/rate?q=Klickbok ett').text
        self.assertIn(f'/my/reco/poster/{self.first.id}', text)
        self.assertNotIn('openlibrary.org', text)

    def test_poster_needs_login_and_a_reco_type(self):
        self.first.image_1920 = PIXEL
        url = f'/my/reco/poster/{self.first.id}'
        self.assertIn('/web/login', self.url_open(url).url)
        other = self.env['clio.media.work.type'].search(
            [('code', 'not in', ('book', 'film', 'series'))], limit=1)
        self.assertTrue(other)
        self.first.work_type_id = other
        self._login(self.anna)
        self.assertEqual(self.url_open(url).status_code, 404)

    def test_wished_book_moves_last_in_catalogue(self):
        queue = self.env['clio.reco.queue']
        work = self.env['clio.media.work'].create(
            {'name': 'AAA Klickbok', 'work_type_id': self.env.ref('clio_media.work_type_book').id})
        before = queue._counts(self.anna, 'book')['all_left']
        queue._answer(self.anna, work, 'wish')
        ids = queue._catalogue(self.anna, 'book', 0, None)[1]
        self.assertGreater(ids.index(work.id), 0)
        self.assertEqual(ids[-1], work.id)
        self.assertEqual(queue._counts(self.anna, 'book')['all_left'], before - 1)

    def test_given_score_is_coloured_but_not_preselected(self):
        self.env['clio.reco.rating'].create(
            {'user_id': self.anna.id, 'work_id': self.first.id, 'score': 4,
             'context_id': self.env.ref('clio_reco.context_bokbetyg').id})
        self._login(self.anna)
        for url in ('/my/reco/rate?q=Klickbok ett', '/my/reco/ratings'):
            text = self.url_open(url).text
            self.assertEqual(text.count('o_reco_given'), 1, url)
            self.assertNotRegex(text, r'class="btn-check"[^>]*checked')
