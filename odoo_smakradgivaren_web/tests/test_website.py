from odoo.tests.common import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestSmakradgivarenWebsite(HttpCase):

    def test_homepage_shows_every_service(self):
        page = self.url_open('/').text
        for url in ('/my/reco', '/my/food', '/my/recipes'):
            self.assertIn(f'href="{url}"', page)
        self.assertNotIn('555-555-5556', page)
        self.assertNotIn('btn_cta', page)
        self.assertIn('<title>Start | Smakrådgivaren</title>', page)

    def test_setup_is_idempotent(self):
        website = self.env.ref('website.default_website')
        self.env['website']._setup_smakradgivaren()
        self.env['website']._setup_smakradgivaren()
        urls = self.env['website.menu'].search([('website_id', '=', website.id)]).mapped('url')
        self.assertEqual(urls.count('/my'), 1)
        self.assertNotIn('/contactus', urls)
        self.assertEqual(website.auth_signup_uninvited, 'b2b')

    def test_portal_home_has_cards_with_icons(self):
        self.env['res.users'].create({
            'name': 'Webbtest portal', 'login': 'webbtest.portal', 'password': 'webbtest.portal',
            'group_ids': [(6, 0, [self.env.ref('base.group_portal').id])],
        })
        self.authenticate('webbtest.portal', 'webbtest.portal')
        page = self.url_open('/my').text
        self.assertIn('portal_reco.svg', page)
        self.assertIn('portal_food.svg', page)
        self.assertNotIn('href="/my/recipes"', page.split('id="wrap"', 1)[-1].split('<footer')[0])
