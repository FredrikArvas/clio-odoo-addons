import re

from odoo.tests import HttpCase, new_test_user, tagged

PASSWORD = 'food-web-test-pw'


@tagged('post_install', '-at_install')
class TestFoodPortal(HttpCase):

    def setUp(self):
        super().setUp()
        self.anna = new_test_user(
            self.env, login='food.anna', password=PASSWORD, groups='base.group_portal')
        self.bo = new_test_user(
            self.env, login='food.bo', password=PASSWORD, groups='base.group_portal')
        self.nuts = self.env.ref('clio_food.item_nuts')
        self.fish = self.env.ref('clio_food.item_fish')
        self.bos_row = self.env['clio.food.preference'].create(
            {'partner_id': self.bo.partner_id.id, 'item_id': self.fish.id, 'level': 'allergy',
             'note': 'Bos hemlighet'})
        self.authenticate('food.anna', PASSWORD)

    def _post(self, url, **data):
        page = self.url_open('/my/food')
        data['csrf_token'] = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
        return self.url_open(url, data=data)

    def _rows(self, user):
        self.env.invalidate_all()
        return user.partner_id.food_preference_ids

    def test_only_own_rows_are_shown(self):
        page = self.url_open('/my/food')
        self.assertEqual(page.status_code, 200)
        self.assertIn('Min matlista', page.text)
        self.assertNotIn('Bos hemlighet', page.text)

    def test_add_then_change_same_item(self):
        self._post('/my/food/add', item_id=self.nuts.id, level='allergy')
        self._post('/my/food/add', item_id=self.nuts.id, level='intolerance')
        rows = self._rows(self.anna)
        self.assertEqual((len(rows), rows.level, rows.source), (1, 'intolerance', 'self'))

    def test_invalid_input_creates_nothing(self):
        self._post('/my/food/add', item_id='abc', level='allergy')
        self._post('/my/food/add', item_id=self.nuts.id, level='hittepå')
        self.assertFalse(self._rows(self.anna))

    def test_cannot_delete_someone_elses_row(self):
        response = self._post('/my/food/delete', preference_id=self.bos_row.id)
        self.assertEqual(response.status_code, 404)
        self.assertTrue(self.bos_row.exists())

    def test_confirm_and_clear_only_own(self):
        self._post('/my/food/add', item_id=self.nuts.id, level='allergy')
        self._post('/my/food/confirm')
        self.env.invalidate_all()
        self.assertTrue(self.anna.partner_id.food_confirmed_date)
        self._post('/my/food/clear')
        self.assertFalse(self._rows(self.anna))
        self.assertFalse(self.anna.partner_id.food_confirmed_date)
        self.assertTrue(self.bos_row.exists())

    def test_anonymous_is_sent_to_login(self):
        self.authenticate(None, None)
        self.assertIn('/web/login', self.url_open('/my/food').url)
