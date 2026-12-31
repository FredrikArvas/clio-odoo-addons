import re
from unittest.mock import patch

from odoo.tests import HttpCase, tagged

PASSWORD = 'reco-web-test-pw'
PIXEL = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGP4z8DwHwAFAAH/iZk9HQAAAABJRU5ErkJggg=='
LLM_POST = 'odoo.addons.clio_reco.wizard.reco_advisor.requests.post'


@tagged('post_install', '-at_install', 'clio_reco_web')
class TestRecoPortal(HttpCase):
    """anna och tora delar smak i en grupp; ute står utanför, ensam har ingen grupp."""

    def setUp(self):
        super().setUp()
        env = self.env
        config = env['ir.config_parameter'].sudo()
        config.set_param('clio_reco.min_overlap', '3')
        config.set_param('clio_reco.min_twin_likes', '1')
        config.set_param('clio_reco.llm_enabled', 'False')
        portal = env.ref('base.group_portal')
        book = env.ref('clio_media.work_type_book')
        context = env.ref('clio_reco.context_bokbetyg')

        def user(key, name, **extra):
            return env['res.users'].with_context(no_reset_password=True).create(dict(
                {'name': name, 'login': f'{key}@web.test', 'password': PASSWORD,
                 'group_ids': [(6, 0, portal.ids)]}, **extra))

        self.anna = user('anna', 'Anna Testsson')
        self.tora = user('tora', 'Tora Testsson')
        self.bot = user('bot', 'Maskin Testsson', reco_is_machine=True)
        self.ute = user('ute', 'Ute Utomstående')
        self.ensam = user('ensam', 'Ensam Testsson')
        env['clio.reco.group'].create({
            'name': 'Testfamilj', 'member_ids': [(6, 0, (self.anna | self.tora | self.bot).ids)]})

        def work(name):
            return env['clio.media.work'].create({'name': name, 'work_type_id': book.id})

        shared = [work(f'Gemensam {i}') for i in range(5)]
        self.tip = work('Tvillingens tips')
        self.read = work('Redan läst av Anna')

        def rate(person, works, scores):
            env['clio.reco.rating'].create([{
                'work_id': w.id, 'context_id': context.id, 'user_id': person.id,
                'score': s, 'origin': 'import'} for w, s in zip(works, scores)])

        for person in (self.anna, self.tora):
            rate(person, shared, [5, 5, 1, 2, 4])
        rate(self.tora, [self.tip, self.read], [5, 5])
        env['clio.reco.reading'].create(
            {'user_id': self.anna.id, 'work_id': self.read.id, 'status': 'read'})

    def _login(self, user):
        self.authenticate(user.login, PASSWORD)

    def _csrf(self):
        page = self.url_open('/my/reco')
        return re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)

    def _run(self, **data):
        data['csrf_token'] = self._csrf()
        with patch(LLM_POST) as llm:
            response = self.url_open('/my/reco', data=data)
        llm.assert_not_called()
        self.assertEqual(response.status_code, 200)
        return response.text

    def _wishes(self, work):
        return self.env['clio.reco.reading'].search(
            [('work_id', '=', work.id), ('status', '=', 'to-read')])

    def test_film_suggestions_and_words(self):
        film = self.env['clio.media.work'].create(
            {'name': 'Påhittad film', 'work_type_id': self.env.ref('clio_media.work_type_film').id})
        context = self.env.ref('clio_reco.context_filmbetyg')
        shared = [self.env['clio.media.work'].create(
            {'name': f'Delad film {i}', 'work_type_id': film.work_type_id.id}) for i in range(5)]
        self.env['clio.reco.rating'].create([
            {'work_id': w.id, 'context_id': context.id, 'user_id': person.id, 'score': score}
            for person in (self.anna, self.tora) for w, score in zip(shared, [5, 5, 1, 2, 4])
        ] + [{'work_id': film.id, 'context_id': context.id, 'user_id': self.tora.id, 'score': 5}])
        self._login(self.anna)
        form = self.url_open('/my/reco?kind=film').text
        self.assertIn('Vad ska vi se härnäst?', form)
        text = self._run(kind='film', person=str(self.anna.id))
        self.assertIn('Påhittad film', text)
        self.assertNotIn('Tvillingens tips', text)
        self.assertIn('Vill se', text)
        self.assertIn('TMDB', text)
        self.assertEqual(self.url_open(f'/my/reco/poster/{film.id}').status_code, 404)
        self.assertEqual(self.url_open(f'/my/reco/poster/{self.tip.id}').status_code, 404)

    def test_book_suggestion_shows_cover(self):
        self.tip.write({'image_1920': PIXEL, 'cover_isbn': '9789100000001'})
        self._login(self.anna)
        text = self._run(kind='book', person=str(self.anna.id))
        self.assertIn(f'/my/reco/poster/{self.tip.id}', text)
        self.assertIn('Bokomslag kommer från', text)

    def test_suggestion_shows_text_and_shop_link(self):
        self.tip.write({'description': '<p>Tipsad text.</p>',
                        'shop_url': 'https://bokhandel.example/tips'})
        self._login(self.anna)
        text = self._run(kind='book', person=str(self.anna.id))
        self.assertIn('Tipsad text.', text)
        self.assertIn('href="https://bokhandel.example/tips"', text)
        self.assertIn('Köp hos', text)

    def test_anonymous_is_sent_to_login(self):
        response = self.url_open('/my/reco', allow_redirects=False)
        self.assertIn(response.status_code, (302, 303))
        self.assertIn('/web/login', response.headers['Location'])

    def test_home_links_to_advisor(self):
        self._login(self.anna)
        self.assertIn('href="/my/reco"', self.url_open('/my').text)

    def test_form_lists_only_group_members(self):
        self._login(self.anna)
        text = self.url_open('/my/reco').text
        self.assertIn('Anna Testsson', text)
        self.assertIn('Tora Testsson', text)
        self.assertNotIn('Ute Utomstående', text)
        self.assertNotIn('Maskin Testsson', text)

    def test_form_has_waiting_notice_and_script(self):
        self._login(self.anna)
        text = self.url_open('/my/reco').text
        self.assertIn('o_reco_form', text)
        self.assertIn('o_reco_wait d-none', text)
        bundle = re.search(r'src="(/web/assets/[^"]*assets_frontend[^"]*\.js)"', text).group(1)
        lazy = re.search(r'data-src="(/web/assets/[^"]+\.js)"', text)
        scripts = self.url_open(bundle).text + (self.url_open(lazy.group(1)).text if lazy else '')
        self.assertIn('o_reco_wait', scripts)

    def test_recommendation_for_self(self):
        self._login(self.anna)
        text = self._run()
        self.assertIn('Tvillingens tips', text)
        self.assertNotIn('Redan läst av Anna', text)
        self.assertIn('smaktvilling', text)

    def test_twin_name_shown_only_when_allowed(self):
        self._login(self.anna)
        self.assertNotIn('Gillad av', self._run())
        self.tora.reco_show_as_twin = True
        self.assertRegex(self._run(), r'Gillad av\s+Tora Testsson')

    def test_outsider_id_in_form_is_ignored(self):
        self._login(self.anna)
        text = self._run(person=str(self.ute.id))
        self.assertIn('Tvillingens tips', text)
        self.assertNotIn('Ute Utomstående', text)

    def test_user_without_group_gets_nothing(self):
        self._login(self.ensam)
        self.assertIn('ingen smakgrupp', self.url_open('/my/reco').text)

    def test_wish_saved_once_for_the_logged_in_user_only(self):
        self._login(self.anna)
        for _attempt in range(2):
            response = self.url_open('/my/reco/wish', data={
                'csrf_token': self._csrf(), 'work_id': str(self.tip.id),
                'user_id': str(self.tora.id)})
            self.assertEqual(response.status_code, 200)
        self.assertEqual(self._wishes(self.tip).user_id, self.anna)
        self.assertEqual(len(self._wishes(self.tip)), 1)

    def test_wish_for_unknown_work_is_not_found(self):
        self._login(self.anna)
        response = self.url_open('/my/reco/wish', data={
            'csrf_token': self._csrf(), 'work_id': '999999999'})
        self.assertEqual(response.status_code, 404)

    def test_post_without_csrf_token_is_rejected(self):
        self._login(self.anna)
        response = self.url_open('/my/reco/wish', data={'work_id': str(self.tip.id)})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(self._wishes(self.tip))

    def test_portal_cannot_read_sensitive_contexts(self):
        contexts = self.env['clio.reco.context'].with_user(self.anna).search([])
        self.assertTrue(contexts)
        self.assertFalse(any(contexts.sudo().mapped('is_sensitive')))
