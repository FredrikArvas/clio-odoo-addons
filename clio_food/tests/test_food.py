from psycopg2 import IntegrityError

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, new_test_user
from odoo.tests.common import TransactionCase, tagged
from odoo.tools import mute_logger


@tagged('post_install', '-at_install')
class TestClioFood(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        ref = cls.env.ref
        cls.nuts = ref('clio_food.item_nuts')
        cls.almond = ref('clio_food.item_almond')
        cls.peanut = ref('clio_food.item_peanut')
        cls.host = new_test_user(
            cls.env, login='food.host', groups='base.group_user,clio_food.group_clio_food_manager')
        cls.outsider = new_test_user(cls.env, login='food.outsider', groups='base.group_user')
        cls.anna = cls.env['res.partner'].create({'name': 'Anna Gäst'})
        cls.bo = cls.env['res.partner'].create({'name': 'Bo Gäst'})

    def _prefer(self, partner, item, level, **values):
        return self.env['clio.food.preference'].create(
            {'partner_id': partner.id, 'item_id': item.id, 'level': level, **values})

    def _guestlist(self, partners):
        wizard = self.env['clio.food.guestlist'].with_user(self.host).create(
            {'partner_ids': [Command.set(partners.ids)]})
        wizard.action_run()
        return wizard

    def test_seed_tree(self):
        self.assertEqual(self.peanut.parent_id, self.nuts)
        self.assertEqual(self.peanut.allergen, 'peanuts')
        self.assertEqual(self.almond.complete_name, 'Nötter och frön / Nötter / Mandel')

    def test_allergens_all_present_in_seed(self):
        items = self.env['clio.food.item']
        expected = {key for key, _label in items._fields['allergen'].selection}
        self.assertEqual(set(items.search([]).mapped('allergen')) - {False}, expected)

    def test_search_on_synonym(self):
        found = self.env['clio.food.item'].name_search('kyckling')
        self.assertIn(self.env.ref('clio_food.item_poultry').id, [r[0] for r in found])

    def test_tree_cycle_is_rejected(self):
        with self.assertRaises(UserError):  # ValidationError ärver UserError
            self.nuts.parent_id = self.almond

    @mute_logger('odoo.sql_db')
    def test_one_row_per_person_and_item(self):
        self._prefer(self.anna, self.nuts, 'allergy')
        with self.assertRaises(IntegrityError), self.env.cr.savepoint():
            self._prefer(self.anna, self.nuts, 'like')

    def test_guestlist_blocks(self):
        self._prefer(self.anna, self.nuts, 'allergy', note='får andnöd')
        self._prefer(self.anna, self.almond, 'ok')
        self._prefer(self.bo, self.env.ref('clio_food.item_coriander'), 'dislike')
        self.anna.action_food_confirm()
        wizard = self._guestlist(self.anna | self.bo)
        self.assertEqual(wizard.excluded_ids.item_id, self.nuts)
        self.assertEqual(wizard.excluded_ids.guests,
                         'Anna Gäst (allergi; tål Mandel; får andnöd)')
        self.assertEqual(wizard.avoid_ids.guests, 'Bo Gäst (ogillar)')
        self.assertEqual(wizard.unknown_ids, self.bo)

    def test_confirmed_guest_without_rows_is_known(self):
        self.anna.action_food_confirm()
        wizard = self._guestlist(self.anna)
        self.assertFalse(wizard.unknown_ids)
        self.assertFalse(wizard.excluded_ids)

    def test_guestlist_requires_guests(self):
        with self.assertRaises(UserError):
            self.env['clio.food.guestlist'].create({}).action_run()

    def test_guestlist_prefilled_from_partner_list(self):
        wizard = self.env['clio.food.guestlist'].with_context(
            active_model='res.partner', active_ids=self.anna.ids).create({})
        self.assertEqual(wizard.partner_ids, self.anna)

    def test_system_admin_gets_manager_group(self):
        admin = new_test_user(self.env, login='food.admin', groups='base.group_system')
        self.assertTrue(admin.has_group('clio_food.group_clio_food_manager'))

    def test_first_menu_is_a_list(self):
        first = self.env.ref('clio_food.menu_clio_food_root').child_id.sorted('sequence')[0]
        self.assertEqual(first.action, self.env.ref('clio_food.action_clio_food_person'))

    def test_outsider_cannot_read_food_data(self):
        preference = self._prefer(self.anna, self.nuts, 'allergy')
        with self.assertRaises(AccessError):
            preference.with_user(self.outsider).read(['level'])
        with self.assertRaises(AccessError):
            self.anna.with_user(self.outsider).read(['food_preference_ids'])
        with self.assertRaises(AccessError):
            self.anna.with_user(self.outsider).read(['food_confirmed_date'])

    def test_partner_form_works_with_and_without_group(self):
        for user in (self.host, self.outsider):
            form = Form(self.anna.with_user(user))
            self.assertEqual(form.name, 'Anna Gäst')

    def test_host_registers_and_clears(self):
        self.anna.food_consent_date = '2026-12-28 12:00:00'
        anna = self.anna.with_user(self.host)
        anna.write({'food_preference_ids': [
            Command.create({'item_id': self.nuts.id, 'level': 'allergy'})]})
        anna.action_food_confirm()
        preference = anna.food_preference_ids
        anna.action_food_clear()
        self.assertFalse(preference.exists())
        self.assertFalse(anna.food_confirmed_date)
        self.assertFalse(self.env['mail.message'].sudo().search(
            [('model', '=', 'clio.food.preference'), ('res_id', '=', preference.id)]))

    def test_nothing_is_posted_on_the_contact(self):
        before = len(self.anna.message_ids)
        self._prefer(self.anna, self.nuts, 'allergy')
        self.anna.action_food_confirm()
        self.assertEqual(len(self.anna.message_ids), before)
