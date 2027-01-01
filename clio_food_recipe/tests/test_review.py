import re

from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tools import mute_logger

PASSWORD = 'recipe-review-test-pw'
GROUP = 'clio_food_recipe.group_clio_food_recipe_portal'


@tagged('post_install', '-at_install')
class TestRecipeReview(HttpCase):

    def setUp(self):
        super().setUp()
        Recipe = self.env['clio.food.recipe']
        Recipe.search([]).active = False
        self.cream = self.env.ref('clio_food.item_cream')
        names = ['Testsoppa', 'Testpaj', 'Testkaka', 'Testbröd', 'Testglass', 'Testsylt',
                 'Testgryta', 'Testbulle']
        self.recipes = Recipe.create([{'name': name} for name in names])
        self.user = new_test_user(
            self.env, login='review.anna', password=PASSWORD, groups='base.group_portal')
        self.user.write({'group_ids': [Command.link(self.env.ref(GROUP).id)]})
        self.partner = self.user.partner_id
        self.host = new_test_user(
            self.env, login='review.host',
            groups='base.group_user,clio_food.group_clio_food_manager')

    def _answer(self, recipe):
        return self.env['clio.food.recipe.rating'].search(
            [('recipe_id', '=', recipe.id), ('partner_id', '=', self.partner.id)])

    def test_dish_type_is_guessed_and_can_be_changed(self):
        soup = self.recipes[0]
        self.assertEqual(soup.dish_type, 'main')
        soup.dish_type = 'side'
        soup.name = 'Testsoppa igen'
        self.assertEqual(soup.dish_type, 'side')

    def test_interest_is_kept_apart_from_rating(self):
        recipe = self.recipes[0]
        recipe._record_answer(self.partner, 'tempting')
        self.assertEqual((self._answer(recipe).rating, self._answer(recipe).interest),
                         (False, 'tempting'))
        self.assertEqual(recipe.like_count, 0)
        recipe._record_answer(self.partner, 'like')
        self.assertEqual(recipe._answers_of(self.partner), {recipe.id: 'like'})
        self.assertEqual(self._answer(recipe).interest, 'tempting')
        recipe._record_answer(self.partner, 'not_tempting')
        self.assertFalse(self._answer(recipe).rating)

    def test_empty_answer_is_refused(self):
        with mute_logger('odoo.sql_db'), self.assertRaises(Exception):
            with self.env.cr.savepoint():
                self.env['clio.food.recipe.rating'].create(
                    {'recipe_id': self.recipes[0].id, 'partner_id': self.partner.id})

    def test_allergy_is_not_asked_about(self):
        first = self.recipes[0]
        first.write({'ingredient_text': '1 dl grädde'})
        first.action_read_ingredients()
        self.env['clio.food.preference'].create(
            {'partner_id': self.partner.id, 'item_id': self.cream.id, 'level': 'allergy'})
        skipped = []
        for _round in range(3):
            picked = self.env['clio.food.recipe']._suggest_for(self.partner, skipped)
            self.assertNotIn(first, picked)
            skipped += picked.ids

    def test_backoffice_wizard(self):
        Review = self.env['clio.food.recipe.review'].with_user(self.host)
        action = Review._open(self.partner)
        review = Review.browse(action['res_id'])
        first_round = [recipe for recipe, _answer in review._shown()]
        self.assertEqual(len(first_round), 5)
        review.answer_1 = 'like'
        review.answer_2 = 'later'
        review.action_save_next()
        self.assertFalse(self._answer(first_round[1]), '"vill inte svara nu" sparas inte')
        self.assertEqual(self._answer(first_round[0]).rating, 'like')
        self.assertEqual(review.answered_count, 1)
        following = [recipe for recipe, _answer in review._shown()]
        self.assertEqual(len(following), 3, 'bara de tre som inte visats')
        self.assertFalse(set(following) & set(first_round))
        self.assertFalse(review.recipe_4_id or review.answer_1)

    def test_wizard_form_shows_source(self):
        self.recipes.write({'source': 'Mormors bok'})
        Review = self.env['clio.food.recipe.review'].with_user(self.host)
        review = Review.browse(Review._open(self.partner)['res_id'])
        self.assertEqual(review.source_1, 'Mormors bok')
        arch = Review.get_views([(False, 'form')])['views']['form']['arch']
        self.assertEqual(arch.count('widget="radio"'), 5)

    def test_portal_round(self):
        self.authenticate('review.anna', PASSWORD)
        self.assertIn('Betygsätt recept', self.url_open('/my/recipes').text)
        page = self.url_open('/my/recipes/rate').text
        token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
        shown = re.search(r'name="shown" value="([^"]+)"', page).group(1)
        ids = [int(i) for i in shown.split(',')]
        self.assertEqual(len(ids), 5)
        response = self.url_open('/my/recipes/rate/save', data={
            'csrf_token': token, 'shown': shown, 'skip': '',
            f'answer_{ids[0]}': 'tempting', f'answer_{ids[1]}': 'hittepå',
            f'answer_{ids[2]}': 'later'})
        self.env.invalidate_all()
        ratings = self.env['clio.food.recipe.rating'].search(
            [('partner_id', '=', self.partner.id)])
        self.assertEqual((ratings.recipe_id.id, ratings.interest), (ids[0], 'tempting'))
        following = re.search(r'name="shown" value="([^"]+)"', response.text).group(1)
        self.assertFalse(set(following.split(',')) & set(shown.split(',')))
        self.assertIn('Lockar', self.url_open(f'/my/recipes/{ids[0]}').text)
        self.assertIn('Lockar', self.url_open('/my/recipes').text)

    def test_internal_user_needs_group(self):
        new_test_user(self.env, login='review.bo', password=PASSWORD, groups='base.group_user')
        self.authenticate('review.bo', PASSWORD)
        self.assertEqual(self.url_open('/my/recipes/rate').status_code, 404)
