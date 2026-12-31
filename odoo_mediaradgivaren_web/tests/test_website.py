from odoo.tests.common import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestWebsite(HttpCase):

    def test_public_homepage(self):
        page = self.url_open('/').text
        for url in ['/my/reco', '/my/reco?kind=film', '/my/reco/rate',
                    '/my/reco/rate?kind=film', '/my/reco/privacy']:
            self.assertIn(f'href="{url}"', page)
        self.assertNotIn('555-555-5556', page)
        self.assertIn('<title>Start | Mediarådgivaren</title>', page)
        self.assertEqual(self.url_open('/my/reco/privacy').status_code, 200)

    def test_signup_is_by_invitation(self):
        self.env['website']._setup_mediaradgivaren()
        self.assertEqual(
            self.env.ref('website.default_website').auth_signup_uninvited, 'b2b')

    def test_login_button_only_for_visitors(self):
        button = 'class="btn btn-primary btn-lg">Logga in</a>'
        self.assertIn(button, self.url_open('/').text)
        self.authenticate('admin', 'admin')
        self.assertNotIn(button, self.url_open('/').text)

    def test_contact_pages_name_the_owner(self):
        for url in ['/contactus', '/contactus-thank-you']:
            page = self.url_open(url).text
            self.assertIn('Org.nr 556652-6132', page)
            self.assertIn('ägs och drivs av Arvas International AB', page)
            for placeholder in ['555-555-5556', '5555-555', 'yourcompany', 'Fake Buena', 'Fejkvägen']:
                self.assertNotIn(placeholder, page)

    def test_footer_links_to_contact(self):
        self.assertIn('href="/contactus"', self.url_open('/').text)
