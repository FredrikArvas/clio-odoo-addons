import re

from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged

PASSWORD = 'recipe-web-test-pw'
GROUP = 'clio_food_recipe.group_clio_food_recipe_portal'


@tagged('post_install', '-at_install')
class TestRecipePortal(HttpCase):

    def setUp(self):
        super().setUp()
        self.anna = new_test_user(
            self.env, login='recipe.anna', password=PASSWORD, groups='base.group_portal')
        self.anna.write({'group_ids': [Command.link(self.env.ref(GROUP).id)]})
        self.bo = new_test_user(
            self.env, login='recipe.bo', password=PASSWORD, groups='base.group_portal')
        self.recipe = self.env['clio.food.recipe'].create({
            'name': 'Testgryta', 'ingredient_text': '1 dl grädde',
            'url': 'javascript:alert(1)'})
        self.recipe.action_read_ingredients()
        self.authenticate('recipe.anna', PASSWORD)
        self.url = f'/my/recipes/{self.recipe.id}'

    def _rate(self, rating):
        page = self.url_open(self.url)
        token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
        response = self.url_open(f'{self.url}/rate', data={'csrf_token': token, 'rating': rating})
        self.env.invalidate_all()
        return response

    def test_list_search_and_page(self):
        self.assertIn('Testgryta', self.url_open('/my/recipes?search=grädde').text)
        self.assertNotIn('Testgryta', self.url_open('/my/recipes?search=finnsinte').text)
        page = self.url_open(self.url).text
        self.assertIn('1 dl grädde', page)
        self.assertIn('inte kontrollerade', page)
        self.assertNotIn('javascript:alert', page)

    def test_own_allergy_is_flagged_but_not_others(self):
        cream = self.env.ref('clio_food.item_cream')
        self.env['clio.food.preference'].create(
            {'partner_id': self.anna.partner_id.id, 'item_id': cream.id, 'level': 'allergy'})
        self.assertIn('Går inte för dig', self.url_open(self.url).text)
        self.anna.partner_id.food_preference_ids.unlink()
        self.env['clio.food.preference'].create(
            {'partner_id': self.bo.partner_id.id, 'item_id': cream.id, 'level': 'allergy'})
        self.assertNotIn('Går inte för dig', self.url_open(self.url).text)

    def test_no_all_clear_without_confirmed_list(self):
        self.recipe.line_ids.filtered(lambda l: not l._is_resolved()).is_harmless = True
        self.recipe.action_confirm_ingredients()
        self.assertNotIn('Inget registrerat krockar', self.url_open(self.url).text)
        self.anna.partner_id.action_food_confirm()
        self.assertIn('Inget registrerat krockar', self.url_open(self.url).text)

    def test_rating_is_own_and_updated(self):
        self._rate('like')
        self._rate('dislike')
        ratings = self.recipe.rating_ids
        self.assertEqual((ratings.partner_id, ratings.rating), (self.anna.partner_id, 'dislike'))
        self.assertEqual(self._rate('hittepå').status_code, 404)

    def test_review_search_and_dish_type(self):
        self.authenticate('recipe.bo', PASSWORD)
        self.assertIn('Testgryta', self.url_open('/my/recipes/rate?search=testgry').text)
        self.assertIn('Inga recept matchar',
                      self.url_open('/my/recipes/rate?search=finnsinte').text)
        self.assertEqual(self.url_open('/my/recipes/rate?dish=hittepå').status_code, 200)

    def test_review_shows_answered_of_total(self):
        recipes = self.env['clio.food.recipe']
        total = recipes.search_count(recipes._shown_domain())
        self.authenticate('recipe.bo', PASSWORD)
        page = ' '.join(self.url_open('/my/recipes/rate').text.split())
        self.assertIn(f'Du har svarat på 0 av {total} recept.', page)

    def test_every_portal_account_sees_recipes(self):
        self.authenticate('recipe.bo', PASSWORD)
        self.assertIn('Testgryta', self.url_open(self.url).text)
        self.assertIn('/my/recipes', self.url_open('/my?skip_start=1').text)

    def test_internal_user_without_group_sees_nothing(self):
        new_test_user(self.env, login='recipe.staff', password=PASSWORD,
                      groups='base.group_user')
        self.authenticate('recipe.staff', PASSWORD)
        for url in ('/my/recipes', self.url, f'{self.url}/image'):
            self.assertEqual(self.url_open(url).status_code, 404, url)
        self.assertNotIn('/my/recipes', self.url_open('/my').text)

    def test_archived_and_anonymous(self):
        self.recipe.active = False
        self.assertEqual(self.url_open(self.url).status_code, 404)
        self.authenticate(None, None)
        self.assertIn('/web/login', self.url_open('/my/recipes').url)
