from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, new_test_user
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestClioFoodRecipe(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        ref = cls.env.ref
        cls.cream = ref('clio_food.item_cream')
        cls.host = new_test_user(
            cls.env, login='recipe.host',
            groups='base.group_user,clio_food.group_clio_food_manager')
        cls.outsider = new_test_user(cls.env, login='recipe.outsider', groups='base.group_user')
        cls.anna = cls.env['res.partner'].create({'name': 'Anna Gäst'})
        cls.bo = cls.env['res.partner'].create({'name': 'Bo Gäst'})

    def _recipe(self, name, text, confirm=True):
        recipe = self.env['clio.food.recipe'].with_user(self.host).create(
            {'name': name, 'ingredient_text': text})
        recipe.action_read_ingredients()
        if confirm:
            recipe.action_confirm_ingredients()
        return recipe

    def _choose(self, partners):
        wizard = self.env['clio.food.recipe.choose'].with_user(self.host).create(
            {'partner_ids': [Command.set(partners.ids)]})
        wizard.action_run()
        return wizard

    def _prefer(self, partner, item, level):
        self.env['clio.food.preference'].create(
            {'partner_id': partner.id, 'item_id': item.id, 'level': level})

    def test_seed_lactose_in_cream(self):
        self.assertIn(self.env.ref('clio_food.item_lactose'), self.cream.contains_ids)

    def test_read_matches_and_flags_unknown_line(self):
        recipe = self._recipe('Sås', '2 dl vispgrädde\nsalt\n1 nypa saffran', confirm=False)
        cream, salt, saffron = recipe.line_ids
        self.assertEqual(cream.item_ids, self.cream)
        self.assertTrue(salt.is_harmless)
        self.assertFalse(saffron.item_ids or saffron.is_harmless)
        self.assertEqual(recipe.unmatched_count, 1)
        with self.assertRaises(UserError):
            recipe.action_confirm_ingredients()
        saffron.is_harmless = True
        recipe.action_confirm_ingredients()
        self.assertTrue(recipe.is_confirmed)

    def test_changes_remove_confirmation_and_keep_corrections(self):
        recipe = self._recipe('Sås', '2 dl vispgrädde')
        recipe.line_ids.item_ids = [Command.link(self.env.ref('clio_food.item_butter').id)]
        self.assertFalse(recipe.is_confirmed)
        recipe.action_confirm_ingredients()
        recipe.ingredient_text = '2 dl vispgrädde\n1 ägg'
        self.assertFalse(recipe.is_confirmed)
        with self.assertRaises(UserError):
            recipe.action_confirm_ingredients()
        recipe.action_read_ingredients()
        self.assertEqual(len(recipe.line_ids[0].item_ids), 2)

    def test_read_requires_text(self):
        recipe = self.env['clio.food.recipe'].create({'name': 'Tom'})
        with self.assertRaises(UserError):
            recipe.action_read_ingredients()
        with self.assertRaises(UserError):
            recipe.action_confirm_ingredients()

    def test_choose_sorts_recipes(self):
        self._prefer(self.anna, self.env.ref('clio_food.item_lactose'), 'intolerance')
        sauce = self._recipe('Gräddsås', '2 dl grädde')
        cod = self._recipe('Torsk', '600 g torsk\nsalt')
        salmon = self._recipe('Lax', '600 g lax')
        unchecked = self._recipe('Okänd', '1 ägg', confirm=False)
        self.env['clio.food.recipe.rating'].create(
            {'recipe_id': salmon.id, 'partner_id': self.bo.id})
        wizard = self._choose(self.anna | self.bo)
        self.assertEqual(wizard.blocked_ids.recipe_id, sauce)
        self.assertEqual(wizard.check_ids.recipe_id, unchecked)
        self.assertEqual(wizard.ok_ids.mapped('recipe_id'), salmon | cod)
        self.assertEqual(wizard.ok_ids[0].recipe_id, salmon)
        self.assertEqual(wizard.unknown_ids, self.anna | self.bo)

    def test_choose_requires_guests(self):
        with self.assertRaises(UserError):
            self.env['clio.food.recipe.choose'].create({}).action_run()

    def test_outsider_has_no_access(self):
        recipe = self._recipe('Torsk', '600 g torsk')
        with self.assertRaises(AccessError):
            recipe.with_user(self.outsider).read(['name'])

    def test_forms_open(self):
        form = Form(self.env['clio.food.recipe'].with_user(self.host))
        form.name = 'Ny'
        self.assertTrue(form.save())
        Form(self.cream.with_user(self.host))
        Form(self.env['clio.food.recipe.choose'].with_user(self.host))
