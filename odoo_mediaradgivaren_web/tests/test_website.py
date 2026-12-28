from odoo.tests.common import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestWebsite(HttpCase):

    def test_public_homepage(self):
        page = self.url_open('/').text
        for url in ['/my/reco', '/my/reco/rate', '/my/reco/privacy']:
            self.assertIn(f'href="{url}"', page)
        self.assertNotIn('555-555-5556', page)
        self.assertIn('<title>Start | Mediarådgivaren</title>', page)
        self.assertEqual(self.url_open('/my/reco/privacy').status_code, 200)

    def test_signup_is_by_invitation(self):
        self.env['website']._setup_mediaradgivaren()
        self.assertEqual(
            self.env.ref('website.default_website').auth_signup_uninvited, 'b2b')
