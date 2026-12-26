"""Recepten i portalen på /my/recipes.

Portalanvändare har ingen modellrätt. Rutterna kräver gruppen för receptportalen,
använder sudo() och räknar alltid på den inloggades egen kontakt. Kontaktens id
tas aldrig från anropet.
"""
from odoo import http
from odoo.http import request

from odoo.addons.clio_food.controllers.portal_preview import preview_partner, preview_values

from ..models.clio_food_recipe import RATINGS

PORTAL_GROUP = 'clio_food_recipe.group_clio_food_recipe_portal'
SEARCH_MAX_LENGTH = 60


class RecipePortal(http.Controller):

    @http.route('/my/recipes', type='http', auth='user', website=True, methods=['GET'])
    def recipe_list(self, search='', **kw):
        if not self._has_access():
            return request.not_found()
        return request.render('clio_food_recipe.portal_recipes',
                              self._list_values(self._own_partner(), search))

    @http.route('/my/recipes/<int:recipe_id>', type='http', auth='user', website=True,
                methods=['GET'])
    def recipe_page(self, recipe_id, **kw):
        recipe = self._recipe(recipe_id)
        if not recipe:
            return request.not_found()
        return request.render('clio_food_recipe.portal_recipe',
                              self._page_values(self._own_partner(), recipe))

    @http.route('/my/preview/<int:partner_id>/recipes', type='http', auth='user', website=True,
                methods=['GET'])
    def preview_list(self, partner_id, search='', **kw):
        partner = preview_partner(partner_id)
        if not partner:
            return request.not_found()
        return request.render('clio_food_recipe.portal_recipes', preview_values(
            partner, dict(self._list_values(partner, search),
                          has_recipes=self._may_see_recipes(partner))))

    @http.route('/my/preview/<int:partner_id>/recipes/<int:recipe_id>', type='http',
                auth='user', website=True, methods=['GET'])
    def preview_page(self, partner_id, recipe_id, **kw):
        partner = preview_partner(partner_id)
        recipe = self._recipe(recipe_id) if partner else False
        if not recipe:
            return request.not_found()
        return request.render('clio_food_recipe.portal_recipe', preview_values(
            partner, dict(self._page_values(partner, recipe),
                          has_recipes=self._may_see_recipes(partner))))

    def _may_see_recipes(self, partner):
        return any(user.has_group(PORTAL_GROUP) for user in partner.user_ids)

    def _list_values(self, partner, search):
        search = (search or '').strip()[:SEARCH_MAX_LENGTH]
        domain = (['|', ('name', 'ilike', search), ('ingredient_text', 'ilike', search)]
                  if search else [])
        recipes = request.env['clio.food.recipe'].sudo().search(domain)
        return {
            'page_name': 'recipes',
            'recipes': recipes,
            'search': search,
            'verdicts': self._verdicts(partner, recipes),
            'own_ratings': self._own_ratings(partner, recipes),
            'rating_labels': dict(RATINGS),
            'list_confirmed': bool(partner.food_confirmed_date),
        }

    def _page_values(self, partner, recipe):
        url = (recipe.url or '').strip()
        return {
            'page_name': 'recipes',
            'recipe': recipe,
            # Länken kan komma från en hämtad webbsida: bara http(s) blir klickbar.
            'link': url if url.lower().startswith(('http://', 'https://')) else '',
            'ingredients': [line.strip() for line in (recipe.ingredient_text or '').splitlines()
                            if line.strip()],
            'verdict': self._verdicts(partner, recipe)[recipe.id],
            'own_rating': self._own_ratings(partner, recipe).get(recipe.id),
            'ratings': RATINGS,
            'list_confirmed': bool(partner.food_confirmed_date),
        }

    @http.route('/my/recipes/<int:recipe_id>/image', type='http', auth='user', website=True,
                methods=['GET'])
    def recipe_image(self, recipe_id, **kw):
        recipe = self._recipe(recipe_id)
        if not recipe or not recipe.image_1024:
            return request.not_found()
        return request.env['ir.binary']._get_image_stream_from(recipe, 'image_1024').get_response()

    @http.route('/my/recipes/<int:recipe_id>/rate', type='http', auth='user', website=True,
                methods=['POST'])
    def recipe_rate(self, recipe_id, rating=None, **post):
        recipe = self._recipe(recipe_id)
        if not recipe or rating not in dict(RATINGS):
            return request.not_found()
        partner = self._own_partner()
        existing = recipe.rating_ids.filtered(lambda r: r.partner_id == partner)
        if existing:
            existing.rating = rating
        else:
            request.env['clio.food.recipe.rating'].sudo().create(
                {'recipe_id': recipe.id, 'partner_id': partner.id, 'rating': rating})
        return request.redirect(f'/my/recipes/{recipe.id}')

    def _has_access(self):
        return request.env.user.has_group(PORTAL_GROUP)

    def _recipe(self, recipe_id):
        """Receptet, eller en tom post om det inte får visas."""
        empty = request.env['clio.food.recipe'].sudo()
        if not self._has_access():
            return empty
        return empty.browse(recipe_id).exists().filtered('active')

    def _own_partner(self):
        return request.env.user.partner_id.sudo()

    def _verdicts(self, partner, recipes):
        rows = request.env['clio.food.recipe.choose'].sudo()._verdicts(partner, recipes)
        return {row['recipe_id']: row for row in rows}

    def _own_ratings(self, partner, recipes):
        return {r.recipe_id.id: r.rating for r in recipes.rating_ids
                if r.partner_id == partner}
