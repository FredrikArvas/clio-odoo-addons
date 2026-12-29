import re

from odoo.tests import HttpCase, tagged

PASSWORD = 'reco-rate-test-pw'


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

    def test_no_score_is_preselected(self):
        self._login(self.anna)
        text = self.url_open('/my/reco/rate').text
        self.assertIn('Klickbok ett', text)
        self.assertNotRegex(text, r'class="btn-check"[^>]*checked')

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
        text = self.url_open('/my/reco/profile').text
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
        self.assertIn('Alla böcker', text)
        self.assertIn('Betygsatta: 1', text)

    def test_save_in_all_tab_stays_there(self):
        self._login(self.anna)
        response = self._post(
            '/my/reco/rate/save', shown=str(self.first.id), view='all', page='1',
            **{f'answer_{self.first.id}': '5'})
        self.assertIn('view=all', response.url)
        self.assertEqual(self._rating(self.anna).score, 5)
