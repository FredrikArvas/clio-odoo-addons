from odoo.tests import HttpCase, new_test_user, tagged

PASSWORD = 'recipe-preview-test-pw'


@tagged('post_install', '-at_install')
class TestRecipePreview(HttpCase):

    def setUp(self):
        super().setUp()
        new_test_user(self.env, login='rpreview.admin', password=PASSWORD,
                      groups='base.group_user,base.group_system')
        new_test_user(self.env, login='rpreview.other', password=PASSWORD,
                      groups='base.group_user,clio_food.group_clio_food_manager')
        self.guest = self.env['res.partner'].create({'name': 'Gästen'})
        self.env['clio.food.preference'].create({
            'partner_id': self.guest.id, 'item_id': self.env.ref('clio_food.item_cream').id,
            'level': 'allergy'})
        self.recipe = self.env['clio.food.recipe'].create(
            {'name': 'Testgryta', 'ingredient_text': '1 dl grädde'})
        self.recipe.action_read_ingredients()
        self.base = f'/my/preview/{self.guest.id}/recipes'

    def test_admin_sees_the_persons_verdict(self):
        self.authenticate('rpreview.admin', PASSWORD)
        for url in (self.base, f'{self.base}/{self.recipe.id}'):
            page = self.url_open(url).text
            self.assertIn('Går inte för dig', page, url)
            self.assertIn('ser alltså inte recepten', page, url)
        self.assertIn('<fieldset disabled="disabled">', page)
        self.assertFalse(self.recipe.rating_ids)

    def test_others_get_nothing(self):
        self.authenticate('rpreview.other', PASSWORD)
        for url in (self.base, f'{self.base}/{self.recipe.id}'):
            self.assertEqual(self.url_open(url).status_code, 404, url)
