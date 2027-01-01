import base64
import io
import json
from unittest.mock import patch

import requests
from PIL import Image

from odoo.exceptions import AccessError, UserError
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
            with form.dish_ids.new() as dish:
                dish.recipe_ids.add(self.recipe)
            with form.dish_ids.new() as dish:
                dish.name = 'Glass'
            with form.drink_ids.new() as drink:
                drink.beverage_id = self.env['clio.food.beverage'].create({'name': 'Cider'})
        return form.record

    def test_form_fills_participants_and_names_dishes(self):
        occasion = self._occasion()
        self.assertEqual(occasion.participant_ids, self.anna | self.bo)
        self.assertEqual(occasion.dish_names, 'Fiskgryta, Glass')
        self.assertEqual(occasion.drink_ids.name, 'Cider')

    def test_read_dishes_copies_lines_and_links_recipes(self):
        recipes = self.env['clio.food.recipe']
        mos = recipes.create({'name': 'Potatismos'})
        bullar = recipes.create({'name': 'Mormors köttbullar'})
        occasion = self.env['clio.food.occasion'].create({
            'name': 'Söndag',
            'food_text': 'Middag:\n- Köttbullar med potatismos\nFiskgryta med potatismos\nGlass'})
        occasion.action_read_dishes()
        self.assertEqual(occasion.dish_ids.mapped('name'),
                         ['Köttbullar med potatismos', 'Fiskgryta med potatismos', 'Glass'])
        self.assertEqual(occasion.dish_ids[0].recipe_ids, bullar | mos)
        self.assertEqual(occasion.dish_ids[1].recipe_ids, self.recipe | mos)
        self.assertFalse(occasion.dish_ids[2].recipe_ids)
        occasion.action_read_dishes()
        self.assertEqual(len(occasion.dish_ids), 3)

    def test_read_dishes_needs_text(self):
        occasion = self.env['clio.food.occasion'].create({'name': 'Tomt'})
        with self.assertRaises(UserError):
            occasion.action_read_dishes()

    def test_dish_needs_name_or_recipe(self):
        occasion = self._occasion()
        with self.assertRaises(UserError):
            self.env['clio.food.dish'].create({'occasion_id': occasion.id})

    def test_check_guests_uses_participants(self):
        occasion = self._occasion()
        action = occasion.action_check_guests()
        wizard = self.env[action['res_model']].browse(action['res_id'])
        self.assertEqual(wizard.partner_ids, self.anna | self.bo)

    def test_copy_keeps_dishes_not_drinks(self):
        copy = self._occasion().copy()
        self.assertEqual(copy.dish_names, 'Fiskgryta, Glass')
        self.assertFalse(copy.drink_ids)

    def test_unlink_removes_dishes(self):
        occasion = self._occasion()
        dishes = occasion.dish_ids
        occasion.unlink()
        self.assertFalse(dishes.exists())

    def _photographed(self, **values):
        output = io.BytesIO()
        Image.new('RGB', (40, 30), 'white').save(output, 'JPEG')
        return self.env['clio.food.occasion'].create(dict(
            values, name='Avsmakning',
            photo_ids=[(0, 0, {'image': base64.b64encode(output.getvalue())})]))

    def _read(self, occasion, menu):
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps({
            'stop_reason': 'end_turn', 'model': 'test-model',
            'usage': {'input_tokens': 10, 'output_tokens': 5},
            'content': [{'type': 'text', 'text': json.dumps(menu)}]}).encode()
        self.env.user.sudo().group_ids |= self.env.ref('clio_food_recipe.group_clio_food_ai')
        with patch.dict('os.environ', {'ANTHROPIC_API_KEY': 'test-key'}), \
                patch('requests.post', return_value=response) as post:
            occasion.action_read_menu()
        return post

    def test_menu_photo_fills_empty_fields(self):
        occasion = self._photographed()
        self._read(occasion, {
            'text': 'Ostron\nAnka', 'dishes': ['Ostron', 'Anka', ' '],
            'drinks': [{'name': 'Chablis', 'producer': 'Testgården', 'vintage': '2022'},
                       {'name': 'Vatten', 'producer': '', 'vintage': ''}]})
        self.assertEqual(occasion.dish_names, 'Ostron, Anka')
        self.assertEqual(occasion.food_text, 'Ostron\nAnka')
        self.assertEqual(occasion.drink_ids.mapped('name'), ['Chablis', 'Vatten'])
        wine = occasion.drink_ids[0]
        self.assertEqual(wine.vintage, '2022')
        self.assertTrue(
            wine.producer_id.name == 'Testgården' or 'Testgården' in wine.comment)

    def test_reading_keeps_what_is_written(self):
        occasion = self._photographed(food_text='Mina ord')
        self._read(occasion, {'text': 'Annat', 'dishes': ['Soppa'], 'drinks': []})
        self.assertEqual(occasion.food_text, 'Mina ord')
        self.assertEqual(occasion.dish_names, 'Soppa')

    def test_reading_needs_permission_and_a_menu(self):
        with self.assertRaises(AccessError):
            self._photographed().action_read_menu()
        with self.assertRaises(UserError):
            self._read(self._photographed(), {'text': '', 'dishes': [], 'drinks': []})

    def test_reading_reuses_the_register(self):
        cider = self.env['clio.food.beverage'].create({'name': 'Cider'})
        occasion = self._photographed()
        self._read(occasion, {'text': '', 'dishes': [], 'drinks': [
            {'name': 'cider', 'producer': '', 'vintage': ''}]})
        self.assertEqual(occasion.drink_ids.beverage_id, cider)
        self.assertEqual(cider.occasion_count, 1)

    def _rate(self, occasion):
        action = occasion.action_ratings()
        return Form(self.env[action['res_model']].browse(action['res_id']),
                    view='clio_food_occasion.view_clio_food_occasion_rate_form')

    def test_ratings_list_recipes_and_save_per_participant(self):
        occasion = self._occasion()
        with self._rate(occasion) as form:
            with form.line_ids.edit(0) as line:
                line.answer = 'like'
        wizard = form.record
        self.assertEqual(wizard.line_ids.partner_id, self.anna | self.bo)
        self.assertEqual(wizard.without_recipe, 'Glass')
        wizard.action_save()
        self.assertEqual(self.recipe.rating_ids.mapped('rating'), ['like'])
        self.assertEqual(
            self._rate(occasion).record.line_ids.filtered('answer').mapped('answer'), ['like'])

    def test_ratings_need_participants(self):
        occasion = self._occasion()
        occasion.participant_ids = False
        with self.assertRaises(UserError):
            occasion.action_ratings()
