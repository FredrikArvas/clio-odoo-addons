from odoo.tests import HttpCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestWebsite(HttpCase):

    def test_public_homepage(self):
        page = self.url_open('/').text
        for url in ['/my/food', '/my/recipes', '/my/food/privacy']:
            self.assertIn(f'href="{url}"', page)
        self.assertNotIn('555-555-5556', page)
        self.assertIn('<title>Start | Matrådgivaren</title>', page)
        self.assertEqual(self.url_open('/my/food/privacy').status_code, 200)

    def test_start_page_is_public_and_links_every_step(self):
        self.assertIn('href="/kom-igang"', self.url_open('/').text)
        response = self.url_open('/kom-igang')
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('/web/login', response.url)
        for url in ['/my/food', '/my/food/profile', '/my/recipes', '/my/food/privacy']:
            self.assertIn(f'href="{url}"', response.text)

    def test_start_card_on_my_page(self):
        self.authenticate('admin', 'admin')
        self.assertIn('/kom-igang', self.url_open('/my').text)

    def test_signup_is_by_invitation(self):
        self.env['website']._setup_matradgivaren()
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

    def test_new_portal_user_meets_the_guide_first(self):
        user = new_test_user(
            self.env, login='ny.medlem', password='ny.medlem-losenord', groups='base.group_portal')
        self.authenticate('ny.medlem', 'ny.medlem-losenord')
        self.assertTrue(self.url_open('/my').url.endswith('/my/food/start'))
        user.partner_id.food_start_date = '2027-01-01'
        self.assertTrue(self.url_open('/my').url.endswith('/my'))

    def test_the_guide_can_be_skipped(self):
        new_test_user(
            self.env, login='ny.medlem', password='ny.medlem-losenord', groups='base.group_portal')
        self.authenticate('ny.medlem', 'ny.medlem-losenord')
        self.assertNotIn('/my/food/start', self.url_open('/my?skip_start=1').url)
        self.assertNotIn('/my/food/start', self.url_open('/my').url)

    def test_menu_for_members_only(self):
        self.env['website']._setup_matradgivaren()
        urls = ['/my', '/my/food', '/my/recipes', '/my/food/circles', '/my/occasions']
        website = self.env.ref('website.default_website')
        menus = self.env['website.menu'].search(
            [('website_id', '=', website.id), ('parent_id', '=', website.menu_id.id)])
        self.assertEqual(sorted(menus.mapped('url')), sorted(urls))
        public = self.env.ref('base.group_public')
        self.assertFalse(menus.filtered(lambda menu: public in menu.group_ids))
