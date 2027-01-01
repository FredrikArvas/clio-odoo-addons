"""Recepten i portalen på /my/recipes.

Portalanvändare har ingen modellrätt. Rutterna kräver gruppen för receptportalen,
använder sudo() och räknar alltid på den inloggades egen kontakt. Kontaktens id
tas aldrig från anropet.
"""
import base64
import io
import logging

from PIL import Image, ImageOps
from werkzeug.urls import url_encode

from odoo import http
from odoo.http import request

from odoo.addons.clio_food.controllers.portal_preview import preview_partner, preview_values

from ..lib.ingredients import without_comments
from ..models.clio_food_recipe import ANSWERS, INTERESTS, LATER, RATINGS

PORTAL_GROUP = 'clio_food_recipe.group_clio_food_recipe_portal'
SEARCH_MAX_LENGTH = 60
SKIP_MAX = 500
SEARCH_RESULT_MAX = 20
ANSWER_LABELS = dict(RATINGS + INTERESTS)
PHOTO_MAX_BYTES = 12 * 1024 * 1024
PHOTO_FORMATS = ('JPEG', 'PNG', 'WEBP')
PHOTO_MAX_SIDE = 1920

_logger = logging.getLogger(__name__)


def _clean_photo(data):
    """Bilden som ny JPEG utan metadata (kameran sparar ofta platsen), eller None."""
    if not data or len(data) > PHOTO_MAX_BYTES:
        return None
    try:
        with Image.open(io.BytesIO(data)) as source:
            if source.format not in PHOTO_FORMATS:
                return None
            image = ImageOps.exif_transpose(source).convert('RGB')
        image.thumbnail((PHOTO_MAX_SIDE, PHOTO_MAX_SIDE))
        output = io.BytesIO()
        image.save(output, 'JPEG', quality=85)
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        _logger.warning('clio_food_recipe: fotot gick inte att läsa: %s', type(exc).__name__)
        return None
    return base64.b64encode(output.getvalue())


class RecipePortal(http.Controller):

    @http.route('/my/recipes', type='http', auth='user', website=True, methods=['GET'])
    def recipe_list(self, search='', **kw):
        if not self._has_access():
            return request.not_found()
        return request.render('clio_food_recipe.portal_recipes',
                              self._list_values(self._own_partner(), search))

    @http.route('/my/recipes/<int:recipe_id>', type='http', auth='user', website=True,
                methods=['GET'])
    def recipe_page(self, recipe_id, photo='', **kw):
        recipe = self._recipe(recipe_id)
        if not recipe:
            return request.not_found()
        return request.render('clio_food_recipe.portal_recipe', dict(
            self._page_values(self._own_partner(), recipe), photo=photo))

    @http.route('/my/recipes/<int:recipe_id>/photo', type='http', auth='user', website=True,
                methods=['POST'])
    def recipe_photo(self, recipe_id, own_photo=None, **post):
        recipe = self._recipe(recipe_id)
        if not recipe or not recipe._takes_photo_from(self._own_partner()):
            return request.not_found()
        upload = request.httprequest.files.get('photo')
        image = _clean_photo(upload.read(PHOTO_MAX_BYTES + 1)) if upload and own_photo else None
        if image:
            recipe._add_own_photo(request.env.user, image)
        return request.redirect(
            f'/my/recipes/{recipe.id}?photo={"saved" if image else "error"}')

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

    @http.route('/my/preview/<int:partner_id>/recipes/<int:recipe_id>/image', type='http',
                auth='user', website=True, methods=['GET'])
    def preview_image(self, partner_id, recipe_id, **kw):
        partner = preview_partner(partner_id)
        recipe = self._recipe(recipe_id) if partner else False
        if not recipe or not recipe._shows_image_to(partner):
            return request.not_found()
        return request.env['ir.binary']._get_image_stream_from(recipe, 'image_1024').get_response()

    def _may_see_recipes(self, partner):
        return any(user.has_group(PORTAL_GROUP) for user in partner.user_ids)

    def _list_values(self, partner, search):
        search = (search or '').strip()[:SEARCH_MAX_LENGTH]
        domain = (['|', ('name', 'ilike', search), ('ingredient_text', 'ilike', search)]
                  if search else [])
        Recipe = request.env['clio.food.recipe'].sudo()
        recipes = Recipe.search(Recipe._shown_domain() + domain)
        return {
            'page_name': 'recipes',
            'recipes': recipes,
            'search': search,
            'verdicts': self._verdicts(partner, recipes),
            'own_ratings': self._own_answers(partner, recipes),
            'rating_labels': ANSWER_LABELS,
            'list_confirmed': bool(partner.food_confirmed_date),
            'shown_images': self._shown_images(partner, recipes),
        }

    def _page_values(self, partner, recipe):
        url = (recipe.url or '').strip()
        return {
            'page_name': 'recipes',
            'recipe': recipe,
            # Länken kan komma från en hämtad webbsida: bara http(s) blir klickbar.
            'link': url if url.lower().startswith(('http://', 'https://')) else '',
            'ingredients': without_comments(recipe.ingredient_text),
            'instructions': recipe._instructions_for(partner),
            'shown_images': self._shown_images(partner, recipe),
            'takes_photo': recipe._takes_photo_from(partner),
            'verdict': self._verdicts(partner, recipe)[recipe.id],
            'own_rating': self._own_answers(partner, recipe).get(recipe.id),
            'answer_groups': [('Har ätit', RATINGS), ('Har inte ätit', INTERESTS)],
            'list_confirmed': bool(partner.food_confirmed_date),
        }

    @http.route('/my/recipes/<int:recipe_id>/image', type='http', auth='user', website=True,
                methods=['GET'])
    def recipe_image(self, recipe_id, **kw):
        recipe = self._recipe(recipe_id)
        if not recipe or not recipe._shows_image_to(self._own_partner()):
            return request.not_found()
        return request.env['ir.binary']._get_image_stream_from(recipe, 'image_1024').get_response()

    @http.route('/my/recipes/<int:recipe_id>/rate', type='http', auth='user', website=True,
                methods=['POST'])
    def recipe_rate(self, recipe_id, rating=None, **post):
        recipe = self._recipe(recipe_id)
        if not recipe or rating not in dict(ANSWERS):
            return request.not_found()
        recipe._record_answer(self._own_partner(), rating)
        return request.redirect(f'/my/recipes/{recipe.id}')

    @http.route('/my/recipes/rate', type='http', auth='user', website=True, methods=['GET'])
    def review_page(self, skip='', search='', dish='', **kw):
        if not self._has_access():
            return request.not_found()
        partner = self._own_partner()
        skipped = self._to_ids(skip)
        recipes = request.env['clio.food.recipe'].sudo()
        search = (search or '').strip()[:SEARCH_MAX_LENGTH]
        dish_types = dict(recipes._fields['dish_type'].selection)
        dish = dish if dish in dish_types else ''
        shown = recipes.search(recipes._shown_domain())
        if search:
            # Den som söker får se även besvarade, för att kunna ändra sitt svar.
            suggested = recipes.search(
                recipes._shown_domain() + ['|', ('name', 'ilike', search),
                                           ('ingredient_text', 'ilike', search)],
                limit=SEARCH_RESULT_MAX)
        else:
            suggested = recipes._suggest_for(partner, skipped, dish_type=dish or None)
        return request.render('clio_food_recipe.portal_review', {
            'page_name': 'recipes',
            'recipes': suggested,
            'shown_images': self._shown_images(partner, suggested),
            'skip': ','.join(map(str, skipped)),
            'later': LATER,
            'answer_groups': [('Har ätit', RATINGS), ('Har inte ätit', INTERESTS)],
            'dish_types': dish_types,
            'dish_choices': [(key, label) for key, label in dish_types.items()
                             if key in shown.mapped('dish_type')],
            'search': search,
            'dish': dish,
            'own_answers': self._own_answers(partner, suggested),
            'answered_count': len(self._own_answers(partner, shown)),
            'total_count': len(shown),
        })

    @http.route('/my/recipes/rate/save', type='http', auth='user', website=True,
                methods=['POST'])
    def review_save(self, shown='', skip='', search='', dish='', **post):
        if not self._has_access():
            return request.not_found()
        partner = self._own_partner()
        unanswered = []
        for recipe_id in self._to_ids(shown):
            recipe = self._recipe(recipe_id)
            answer = post.get(f'answer_{recipe_id}')
            if recipe and answer in dict(ANSWERS):
                recipe._record_answer(partner, answer)
            else:
                unanswered.append(recipe_id)
        skipped = ','.join(map(str, (self._to_ids(skip) + unanswered)[-SKIP_MAX:]))
        query = url_encode({key: value for key, value in (
            ('skip', skipped), ('search', search[:SEARCH_MAX_LENGTH]), ('dish', dish)) if value})
        return request.redirect(f'/my/recipes/rate?{query}')

    @staticmethod
    def _to_ids(value):
        parts = (value or '').split(',')[-SKIP_MAX:]
        return [int(part) for part in parts if part.isdecimal()]

    def _has_access(self):
        return request.env.user.has_group(PORTAL_GROUP)

    def _recipe(self, recipe_id):
        """Receptet, eller en tom post om det inte får visas."""
        empty = request.env['clio.food.recipe'].sudo()
        if not self._has_access():
            return empty
        return empty.browse(recipe_id).exists().filtered_domain(
            empty._shown_domain()).filtered('active')

    def _own_partner(self):
        return request.env.user.partner_id.sudo()

    def _shown_images(self, partner, recipes):
        return {recipe.id for recipe in recipes if recipe._shows_image_to(partner)}

    def _verdicts(self, partner, recipes):
        rows = request.env['clio.food.recipe.choose'].sudo()._verdicts(partner, recipes)
        return {row['recipe_id']: row for row in rows}

    def _own_answers(self, partner, recipes):
        return recipes._answers_of(partner)
