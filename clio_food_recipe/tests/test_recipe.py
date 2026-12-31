import base64
import io
import json
from unittest.mock import patch

import requests
from PIL import Image

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, new_test_user
from odoo.tests.common import TransactionCase, tagged


PIXEL = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='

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
        # En databas med riktig data kan redan ha salt och saffran som födoämnen
        for item in self.env['clio.food.item'].search(['|', ('name', '=ilike', 'salt'),
                                                       ('name', '=ilike', 'saffran')]):
            item.name = f'Omdöpt i testet {item.id}'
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

    def test_commenting_out_a_line_lets_the_recipe_be_confirmed(self):
        recipe = self._recipe('Sås', 'Till såsen\n2 dl vispgrädde', confirm=False)
        self.assertEqual(len(recipe.line_ids), 2)
        recipe.ingredient_text = '# Till såsen\n2 dl vispgrädde\n// [?] oklart på kortet'
        recipe.action_confirm_ingredients()
        self.assertTrue(recipe.is_confirmed)
        self.assertEqual(recipe.line_ids.mapped('name'), ['2 dl vispgrädde'])

    def test_attest_records_who_and_is_dropped_on_change(self):
        recipe = self._recipe('Torsk', '600 g torsk', confirm=False)
        self.assertEqual(recipe.added_by_id, self.host)
        with self.assertRaises(UserError):
            recipe.action_attest_rights()
        recipe.rights_basis = 'other'
        with self.assertRaises(UserError):
            recipe.action_attest_rights()
        recipe.rights_basis = 'own'
        recipe.action_attest_rights()
        self.assertEqual(recipe.attested_by_id, self.host)
        self.assertTrue(recipe.attested_text and recipe.attested_date)
        recipe.rights_basis = 'own'
        self.assertTrue(recipe.attested_by_id)
        self.env['clio.food.recipe.card'].with_user(self.host).create(
            {'recipe_id': recipe.id, 'image': PIXEL})
        self.assertFalse(recipe.attested_by_id)
        recipe.action_attest_rights()
        recipe.image_1920 = PIXEL
        self.assertFalse(recipe.attested_by_id)
        self.assertEqual(recipe.image_added_by_id, self.host)

    def test_attest_cannot_be_written_by_hand(self):
        recipe = self._recipe('Torsk', '600 g torsk', confirm=False)
        with self.assertRaises(AccessError):
            recipe.write({'attested_by_id': self.host.id})
        with self.assertRaises(AccessError):
            self.env['clio.food.recipe'].with_user(self.host).create(
                {'name': 'Fusk', 'added_by_id': self.env.uid})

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
            {'recipe_id': salmon.id, 'partner_id': self.bo.id, 'rating': 'like'})
        wizard = self._choose(self.anna | self.bo)
        # Databasen kan ha andra recept (importerade), så jämför bara testets egna.
        mine = sauce | cod | salmon | unchecked
        ok = [line.recipe_id for line in wizard.ok_ids if line.recipe_id in mine]
        self.assertEqual(wizard.blocked_ids.recipe_id & mine, sauce)
        self.assertEqual(wizard.check_ids.recipe_id & mine, unchecked)
        self.assertEqual(ok, [salmon, cod])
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

    def _with_card(self, **values):
        buffer = io.BytesIO()
        Image.new('RGB', (60, 40), 'white').save(buffer, 'PNG')
        card = base64.b64encode(buffer.getvalue())
        return self.env['clio.food.recipe'].with_user(self.host).create(
            dict(values, card_ids=[Command.create({'image': card})]))

    def _read(self, recipe, ingredients=('2 dl grädde',), error=None):
        response = requests.Response()
        response.status_code = 200
        answer = {'title': 'Gräddsås', 'ingredients': list(ingredients), 'instructions': 'Koka.'}
        response._content = json.dumps({
            'stop_reason': 'end_turn',
            'content': [{'type': 'text', 'text': json.dumps(answer)}]}).encode()
        with patch.dict('os.environ', {'ANTHROPIC_API_KEY': 'test-key'}), \
                patch('requests.post', return_value=response, side_effect=error) as post:
            recipe.action_read_cards()
        return post

    def _grant_ai(self):
        self.host.group_ids = [Command.link(
            self.env.ref('clio_food_recipe.group_clio_food_ai').id)]

    def test_reading_cards_needs_the_extra_group(self):
        recipe = self._with_card()
        with self.assertRaises(AccessError):
            self._read(recipe)

    def test_cards_fill_the_recipe_unconfirmed(self):
        self._grant_ai()
        recipe = self._with_card()
        post = self._read(recipe)
        sent = post.call_args.kwargs['json']['messages'][0]['content'][0]
        self.assertEqual(sent['source']['media_type'], 'image/jpeg')
        self.assertEqual(recipe.name, 'Gräddsås')
        self.assertEqual(recipe.instructions, 'Koka.')
        self.assertEqual(recipe.line_ids.item_ids, self.cream)
        self.assertFalse(recipe.is_confirmed)
        with self.assertRaises(UserError):
            self._read(recipe)

    def test_unreadable_words_block_confirmation(self):
        self._grant_ai()
        recipe = self._with_card(name='Mormors')
        self._read(recipe, ingredients=['2 dl [?]', '1 ägg'])
        self.assertEqual(recipe.name, 'Mormors')
        recipe.line_ids[0].is_harmless = True
        with self.assertRaises(UserError):
            recipe.action_confirm_ingredients()

    def test_timeout_becomes_a_user_error(self):
        self._grant_ai()
        recipe = self._with_card()
        with self.assertRaises(UserError):
            self._read(recipe, error=requests.Timeout())
        self.assertFalse(recipe.ingredient_text)

    def test_default_model_is_the_simplest_and_admin_can_change_it(self):
        self._grant_ai()
        recipe = self._with_card()
        post = self._read(recipe)
        self.assertEqual(post.call_args.kwargs['json']['model'], 'claude-haiku-5-5')
        self.assertIn('claude-haiku-5-5', recipe.message_ids[0].body)

        admin = new_test_user(self.env, login='recipe.admin', groups='base.group_system')
        response = requests.Response()
        response.status_code = 200
        yes = {'supported': True}
        response._content = json.dumps({'data': [
            {'id': name, 'display_name': name,
             'capabilities': {'image_input': yes, 'structured_outputs': yes}}
            for name in ('claude-haiku-5-5', 'claude-sonnet-5-6')]}).encode()
        settings = self.env['clio.food.ai.settings'].with_user(admin)
        with patch.dict('os.environ', {'ANTHROPIC_API_KEY': 'test-key'}), \
                patch('requests.get', return_value=response):
            wizard = settings.browse(settings.action_open()['res_id'])
        self.assertEqual(wizard.model_id.model_id, 'claude-haiku-5-5')
        wizard.model_id = wizard.model_ids.filtered(
            lambda m: m.model_id == 'claude-sonnet-5-6')
        wizard.action_save()
        self.assertEqual(settings._current_model(), 'claude-sonnet-5-6')

    def test_only_admin_can_open_model_settings(self):
        with self.assertRaises(AccessError):
            self.env['clio.food.ai.settings'].with_user(self.host).action_open()

    def test_model_list_failure_is_a_user_error(self):
        with patch.dict('os.environ', {'ANTHROPIC_API_KEY': 'test-key'}), \
                patch('requests.get', side_effect=requests.ConnectionError()):
            with self.assertRaises(UserError):
                self.env['clio.food.ai.settings'].action_open()

    def test_group_names_do_not_match_recipe_text(self):
        vocabulary = self.env['clio.food.item']._vocabulary()
        groups = set(self.env['clio.food.item'].search([('is_group', '=', True)]).ids)
        self.assertTrue(groups)
        for ids in vocabulary.values():
            self.assertFalse(ids & groups)
        self.assertIn(self.env.ref('clio_food.item_eggs').id, vocabulary['ägg'])
