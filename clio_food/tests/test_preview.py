from odoo.exceptions import AccessError
from odoo.tests import HttpCase, new_test_user, tagged

PASSWORD = 'food-preview-test-pw'


@tagged('post_install', '-at_install')
class TestFoodPreview(HttpCase):

    def setUp(self):
        super().setUp()
        new_test_user(self.env, login='preview.admin', password=PASSWORD,
                      groups='base.group_user,base.group_system')
        self.manager = new_test_user(
            self.env, login='preview.manager', password=PASSWORD,
            groups='base.group_user,clio_food.group_clio_food_manager')
        self.guest = self.env['res.partner'].create({'name': 'Gästen Utan Konto'})
        self.env['clio.food.preference'].create({
            'partner_id': self.guest.id, 'item_id': self.env.ref('clio_food.item_fish').id,
            'level': 'allergy', 'note': 'Gästens anteckning'})
        self.url = f'/my/preview/{self.guest.id}/food'

    def test_admin_sees_the_persons_page_without_working_forms(self):
        self.authenticate('preview.admin', PASSWORD)
        page = self.url_open(self.url).text
        self.assertIn('Gästens anteckning', page)
        self.assertIn('Förhandsvisning', page)
        self.assertIn('<fieldset id="o_food_content" disabled="disabled">', page)

    def test_only_system_administrators(self):
        for login in ('preview.manager',):
            self.authenticate(login, PASSWORD)
            self.assertEqual(self.url_open(self.url).status_code, 404)
        with self.assertRaises(AccessError):
            self.guest.with_user(self.manager).action_food_portal_preview()
        self.authenticate(None, None)
        self.assertIn('/web/login', self.url_open(self.url).url)

    def test_own_page_is_unchanged(self):
        self.authenticate('preview.admin', PASSWORD)
        page = self.url_open('/my/food').text
        self.assertNotIn('Förhandsvisning', page)
        self.assertNotIn('disabled="disabled"', page)
