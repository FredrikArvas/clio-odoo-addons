from odoo.exceptions import UserError
from odoo.tests import Form, TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestOccasion(TransactionCase):

    def setUp(self):
        super().setUp()
        self.env = self.env(user=new_test_user(
            self.env, login='occasion.host',
            groups='base.group_user,clio_food.group_clio_food_user'))
        partners = self.env['res.partner'].sudo()
        self.anna, self.bo, self.waiting = partners.create(
            [{'name': 'Anna'}, {'name': 'Bo'}, {'name': 'Väntar'}])
        self.circle = self.env['clio.food.circle'].create({'name': 'Nyårsgänget'})
        self.env['clio.food.membership'].create([
            {'circle_id': self.circle.id, 'partner_id': self.anna.id},
            {'circle_id': self.circle.id, 'partner_id': self.waiting.id, 'is_pending': True}])
        self.recipe = self.env['clio.food.recipe'].create({'name': 'Fiskgryta'})

    def _occasion(self):
        with Form(self.env['clio.food.occasion']) as form:
            form.name = 'Nyår'
            form.participant_ids.add(self.bo)
            form.circle_ids.add(self.circle)
            with form.menu_ids.new() as menu:
                menu.name = 'Middag'
                with menu.dish_ids.new() as dish:
                    dish.recipe_ids.add(self.recipe)
                with menu.dish_ids.new() as dish:
                    dish.name = 'Glass'
            with form.drink_ids.new() as drink:
                drink.name = 'Cider'
        return form.record

    def test_form_fills_participants_and_names_dishes(self):
        occasion = self._occasion()
        self.assertEqual(occasion.participant_ids, self.anna | self.bo)
        self.assertEqual(occasion.dish_names, 'Fiskgryta, Glass')
        self.assertEqual(occasion.drink_ids.name, 'Cider')

    def test_dish_needs_name_or_recipe(self):
        menu = self._occasion().menu_ids
        with self.assertRaises(UserError):
            self.env['clio.food.dish'].create({'menu_id': menu.id})

    def test_check_guests_and_ratings_use_participants(self):
        occasion = self._occasion()
        action = occasion.action_check_guests()
        wizard = self.env[action['res_model']].browse(action['res_id'])
        self.assertEqual(wizard.partner_ids, self.anna | self.bo)
        ratings = occasion.action_ratings()
        self.assertEqual(ratings['context']['default_recipe_id'], self.recipe.id)

    def test_copy_keeps_menu_not_drinks(self):
        copy = self._occasion().copy()
        self.assertEqual(copy.dish_names, 'Fiskgryta, Glass')
        self.assertFalse(copy.drink_ids)

    def test_unlink_removes_menus_and_dishes(self):
        occasion = self._occasion()
        dishes = occasion.menu_ids.dish_ids
        occasion.unlink()
        self.assertFalse(dishes.exists())
