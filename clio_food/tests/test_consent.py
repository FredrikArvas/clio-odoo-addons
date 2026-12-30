import re

from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, new_test_user, tagged

from .test_portal import PASSWORD


@tagged('post_install', '-at_install')
class TestFoodConsent(HttpCase):

    def setUp(self):
        super().setUp()
        self.anna = new_test_user(
            self.env, login='consent.anna', password=PASSWORD, groups='base.group_portal')
        self.admin_user = new_test_user(
            self.env, login='consent.admin',
            groups='base.group_user,clio_food.group_clio_food_manager')
        self.partner = self.anna.partner_id
        self.nuts = self.env.ref('clio_food.item_nuts')
        self.authenticate('consent.anna', PASSWORD)

    def _post(self, url, **data):
        page = self.url_open('/my/food')
        data['csrf_token'] = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
        return self.url_open(url, data=data)

    def _rows(self):
        self.env.invalidate_all()
        return self.partner.food_preference_ids

    def test_allergy_needs_consent_and_withdrawal_removes_it(self):
        self._post('/my/food/set', item_id=self.nuts.id, level='allergy')
        self._post('/my/food/confirm')
        self.assertFalse(self._rows())
        self.assertFalse(self.partner.food_confirmed_date)
        self._post('/my/food/set', item_id=self.nuts.id, level='like')
        self.assertEqual(self._rows().level, 'like')
        self._post('/my/food/consent', accept='1')
        self._post('/my/food/set', item_id=self.nuts.id, level='allergy')
        self._post('/my/food/confirm')
        self.assertEqual(self._rows().level, 'allergy')
        self.assertTrue(self.partner.food_confirmed_date)
        self._post('/my/food/consent/withdraw')
        self.assertFalse(self._rows())
        self.assertFalse(self.partner.food_consent_date)
        self.assertFalse(self.partner.food_confirmed_date)

    def test_nobody_else_can_consent_or_register(self):
        partner = self.partner.with_user(self.admin_user)
        with self.assertRaises(AccessError):
            partner.write({'food_consent_date': '2026-12-28 12:00:00'})
        preference = self.env['clio.food.preference'].with_user(self.admin_user)
        with self.assertRaises(UserError):
            preference.create(
                {'partner_id': partner.id, 'item_id': self.nuts.id, 'level': 'allergy'})
        with self.assertRaises(UserError):
            partner.action_food_confirm()

    def test_settings_live_on_the_profile_page(self):
        self._post('/my/food/consent', accept='1')
        self.assertNotIn('/my/food/consent/withdraw', self.url_open('/my/food').text)
        self.assertNotIn('/my/food/clear', self.url_open('/my/food').text)
        profile = self.url_open('/my/food/profile').text
        self.assertIn('/my/food/consent/withdraw', profile)
        self.assertIn('/my/food/clear', profile)
        self.assertIn('/my/food/profile', self._post('/my/food/consent/withdraw').url)

    def test_privacy_page_is_public(self):
        self.authenticate(None, None)
        self.assertIn('Arvas International AB', self.url_open('/my/food/privacy').text)
