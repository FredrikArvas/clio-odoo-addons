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
        (self.anna | self.bo).partner_id.food_consent_date = '2026-12-28 12:00:00'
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
        self._post('/my/food/set', item_id=self.nuts.id, level='intolerance')
        self._post('/my/food/set', item_id=self.nuts.id, level='allergy')
        rows = self._rows(self.anna)
        self.assertEqual((len(rows), rows.level, rows.source), (1, 'allergy', 'self'))

    def test_weakening_needs_confirmation(self):
        self._post('/my/food/set', item_id=self.nuts.id, level='allergy', note='Sedan barn')
        for level in ('', 'intolerance', 'like'):
            page = self._post('/my/food/set', item_id=self.nuts.id, level=level)
            self.assertIn('skyddet blir svagare', page.text)
            self.assertEqual(self._rows(self.anna).level, 'allergy')
        self._post('/my/food/set', item_id=self.nuts.id, level='intolerance', confirmed='1')
        rows = self._rows(self.anna)
        self.assertEqual((len(rows), rows.level, rows.source), (1, 'intolerance', 'self'))

    def test_invalid_input_creates_nothing(self):
        self._post('/my/food/add', item_id='abc', level='allergy')
        self._post('/my/food/add', item_id=self.nuts.id, level='hittepå')
        self.assertFalse(self._rows(self.anna))

    def test_removing_never_touches_someone_elses_row(self):
        self._post('/my/food/set', item_id=self.fish.id, level='', confirmed='1')
        self.env.invalidate_all()
        self.assertEqual(self.bos_row.level, 'allergy')

    def test_missing_level_removes_nothing(self):
        self._post('/my/food/set', item_id=self.nuts.id, level='like')
        self._post('/my/food/set', item_id=self.nuts.id, confirmed='1')
        self.assertEqual(self._rows(self.anna).level, 'like')

    def test_like_does_not_go_under_an_allergy(self):
        almond = self.env.ref('clio_food.item_almond')
        self._post('/my/food/set', item_id=self.nuts.id, level='allergy')
        page = self._post('/my/food/set', item_id=almond.id, level='like')
        self.assertIn('Ärvt: Allergi', page.text)
        self.assertEqual(self._rows(self.anna).item_id, self.nuts)

    def test_neutral_and_forms(self):
        mushroom = self.env.ref('clio_food.item_mushroom')
        self._post('/my/food/set', item_id=mushroom.id, level='neutral')
        self.assertEqual(self._rows(self.anna).level, 'neutral')
        self._post('/my/food/set', item_id=mushroom.id, level='avoid')
        page = self._post('/my/food/set', item_id=mushroom.id, toggle_form='ok_blended')
        self.assertTrue(self._rows(self.anna).ok_blended)
        self.assertIn('går bra mixad', page.text)

    def test_confirm_and_clear_only_own(self):
        self._post('/my/food/add', item_id=self.nuts.id, level='allergy')
        self._post('/my/food/confirm')
        self.env.invalidate_all()
        self.assertTrue(self.anna.partner_id.food_confirmed_date)
        self._post('/my/food/clear')
        self.assertFalse(self._rows(self.anna))
        self.assertFalse(self.anna.partner_id.food_confirmed_date)
        self.assertTrue(self.bos_row.exists())

    def test_suggested_item_gets_its_family(self):
        self._post('/my/food/add', new_name='rotselleri', level='allergy')
        item = self._rows(self.anna).item_id
        self.assertEqual((item.name, item.parent_id),
                         ('Rotselleri', self.env.ref('clio_food.item_celery')))
        self.assertEqual(item.allergen, 'celery')

    def test_anonymous_is_sent_to_login(self):
        self.authenticate(None, None)
        self.assertIn('/web/login', self.url_open('/my/food').url)
