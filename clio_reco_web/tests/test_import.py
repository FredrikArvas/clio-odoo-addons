import re

from odoo.tests import HttpCase, tagged

PASSWORD = 'reco-import-test-pw'
HEADER = 'Book Id,Title,Author,ISBN,ISBN13,My Rating,Exclusive Shelf,Date Read,Date Added'
CSV = (HEADER + '\n1,Påhittad uppladdning,Tora Testsson,,,4,read,2025/01/02,2025/01/01\n').encode('utf-8')


@tagged('post_install', '-at_install', 'clio_reco_web')
class TestRecoImportPortal(HttpCase):
    """Egen uppladdning. Endast påhittade titlar."""

    def setUp(self):
        super().setUp()

        def user(key):
            return self.env['res.users'].with_context(no_reset_password=True).create({
                'name': key.title(), 'login': f'{key}@import.test', 'password': PASSWORD,
                'group_ids': [(6, 0, self.env.ref('base.group_portal').ids)]})

        self.anna = user('anna')
        self.bo = user('bo')

    def _upload(self, content, source='goodreads', **data):
        page = self.url_open(f'/my/reco/import/{source}').text
        token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
        return self.url_open(f'/my/reco/import/{source}', data=dict(data, csrf_token=token),
                             files={'file': ('export.csv', content, 'text/csv')})

    def _readings(self, user):
        return self.env['clio.reco.reading'].search([('user_id', '=', user.id)])

    def test_anonymous_is_sent_to_login(self):
        self.assertIn('/web/login', self.url_open('/my/reco/import/netflix').url)

    def test_each_service_has_its_own_page_with_images(self):
        self.authenticate(self.anna.login, PASSWORD)
        for source in ('goodreads', 'netflix', 'storytel'):
            text = self.url_open(f'/guide/{source}').text
            images = re.findall(r'src="(/clio_reco_web/static/src/img/guide/[^"]+)"', text)
            self.assertTrue(images)
            for image in images:
                self.assertEqual(self.url_open(image).status_code, 200, image)

    def test_start_page_links_every_step(self):
        self.authenticate(self.anna.login, PASSWORD)
        text = self.url_open('/kom-igang').text
        for url in ('/guide/goodreads', '/guide/netflix', '/guide/storytel',
                    '/my/reco/rate', '/my/reco/profile', '/my/reco/groups'):
            self.assertIn(f'href="{url}"', text)

    def test_guides_are_public_tracked_website_pages(self):
        for url in ('/kom-igang', '/guide/goodreads', '/guide/netflix', '/guide/storytel'):
            response = self.url_open(url)
            self.assertEqual(response.status_code, 200, url)
            self.assertNotIn('/web/login', response.url)
            self.assertTrue(self.env['website.page'].search([('url', '=', url)]).track, url)

    def test_unknown_service_is_not_found(self):
        self.authenticate(self.anna.login, PASSWORD)
        self.assertEqual(self.url_open('/my/reco/import/annat').status_code, 404)

    def test_preview_writes_nothing(self):
        self.authenticate(self.anna.login, PASSWORD)
        response = self._upload(CSV, action='preview')
        self.assertIn('inget är sparat', response.text)
        self.assertFalse(self._readings(self.anna))

    def test_import_goes_to_own_account_only(self):
        self.authenticate(self.anna.login, PASSWORD)
        response = self._upload(CSV, action='import', user_id=str(self.bo.id))
        self.assertIn('Nya läsningar', response.text)
        self.assertEqual(self._readings(self.anna).work_id.name, 'Påhittad uppladdning')
        self.assertFalse(self._readings(self.bo))

    def test_wrong_file_gives_a_message(self):
        self.authenticate(self.anna.login, PASSWORD)
        response = self._upload(b'fel,fil\n1,2\n', action='import')
        self.assertEqual(response.status_code, 200)
        self.assertIn('Saknar', response.text)
        self.assertFalse(self._readings(self.anna))

    def test_netflix_file_is_read(self):
        self.authenticate(self.anna.login, PASSWORD)
        self._upload('Title,Date\n"Påhittad film","1/2/25"\n'.encode('utf-8'),
                     source='netflix', action='import')
        self.assertEqual(self._readings(self.anna).source, 'netflix')
