"""Tillfällena i portalen på /my/occasions. Enbart läsning.

Rutterna använder sudo() och räknar alltid på den inloggades egen kontakt.
Kontaktens id tas aldrig från anropet, utom i förhandsvisningen för
systemadministratörer.
"""
import base64

from odoo import http
from odoo.http import request

from odoo.addons.clio_food.controllers.portal_preview import preview_partner, preview_values
from odoo.addons.clio_food_recipe.controllers.portal import _clean_photo
from odoo.addons.clio_food_recipe.models.clio_food_recipe import RATINGS


class OccasionPortal(http.Controller):

    @http.route('/my/occasions', type='http', auth='user', website=True, methods=['GET'])
    def occasion_list(self, **kw):
        return request.render('clio_food_occasion.portal_occasions',
                              self._list_values(self._own_partner()))

    @http.route('/my/occasions/<int:occasion_id>', type='http', auth='user', website=True,
                methods=['GET'])
    def occasion_page(self, occasion_id, **kw):
        occasion = self._occasion(self._own_partner(), occasion_id)
        if not occasion:
            return request.not_found()
        return request.render('clio_food_occasion.portal_occasion',
                              self._page_values(self._own_partner(), occasion))

    @http.route('/my/occasions/<int:occasion_id>/photo/<int:photo_id>', type='http',
                auth='user', website=True, methods=['GET'])
    def occasion_photo(self, occasion_id, photo_id, **kw):
        return self._photo_response(self._own_partner(), occasion_id, photo_id)

    @http.route('/my/occasions/<int:occasion_id>/drink/<int:drink_id>/image', type='http',
                auth='user', website=True, methods=['GET'])
    def drink_image(self, occasion_id, drink_id, **kw):
        return self._drink_response(self._own_partner(), occasion_id, drink_id)

    @http.route('/my/preview/<int:partner_id>/occasions', type='http', auth='user',
                website=True, methods=['GET'])
    def preview_list(self, partner_id, **kw):
        partner = preview_partner(partner_id)
        if not partner:
            return request.not_found()
        return request.render('clio_food_occasion.portal_occasions',
                              preview_values(partner, self._list_values(partner)))

    @http.route('/my/preview/<int:partner_id>/occasions/<int:occasion_id>', type='http',
                auth='user', website=True, methods=['GET'])
    def preview_page(self, partner_id, occasion_id, **kw):
        partner = preview_partner(partner_id)
        occasion = self._occasion(partner, occasion_id) if partner else False
        if not occasion:
            return request.not_found()
        return request.render('clio_food_occasion.portal_occasion',
                              preview_values(partner, self._page_values(partner, occasion)))

    @http.route('/my/preview/<int:partner_id>/occasions/<int:occasion_id>/photo/<int:photo_id>',
                type='http', auth='user', website=True, methods=['GET'])
    def preview_photo(self, partner_id, occasion_id, photo_id, **kw):
        partner = preview_partner(partner_id)
        if not partner:
            return request.not_found()
        return self._photo_response(partner, occasion_id, photo_id)

    @http.route('/my/preview/<int:partner_id>/occasions/<int:occasion_id>'
                '/drink/<int:drink_id>/image', type='http', auth='user', website=True,
                methods=['GET'])
    def preview_drink_image(self, partner_id, occasion_id, drink_id, **kw):
        partner = preview_partner(partner_id)
        if not partner:
            return request.not_found()
        return self._drink_response(partner, occasion_id, drink_id)

    def _own_partner(self):
        return request.env.user.partner_id.sudo()

    def _occasions(self):
        return request.env['clio.food.occasion'].sudo()

    def _occasion(self, partner, occasion_id):
        """Tillfället, eller en tom post om personen inte får se det."""
        Occasion = self._occasions()
        return Occasion.search(
            [('id', '=', occasion_id)] + Occasion._visible_domain(partner), limit=1)

    def _photo_response(self, partner, occasion_id, photo_id):
        occasion = self._occasion(partner, occasion_id)
        photo = occasion.photo_ids.filtered(lambda p: p.id == photo_id)
        return self._image_response(photo.image if photo else False)

    def _drink_response(self, partner, occasion_id, drink_id):
        occasion = self._occasion(partner, occasion_id)
        drink = occasion.drink_ids.filtered(lambda d: d.id == drink_id)
        return self._image_response(drink.image if drink else False)

    def _image_response(self, data):
        # Bilder från administrationen kan ha kvar platsuppgifter: rensa innan de lämnas ut.
        cleaned = _clean_photo(base64.b64decode(data)) if data else None
        if not cleaned:
            return request.not_found()
        return request.make_response(base64.b64decode(cleaned), headers=[
            ('Content-Type', 'image/jpeg'), ('Cache-Control', 'private, max-age=3600')])

    def _shown_recipes(self, occasions):
        """Kvällens recept som får visas."""
        recipes = occasions.dish_ids.recipe_ids
        return recipes.filtered_domain(recipes._shown_domain()).filtered('active')

    def _dish_title(self, dish, recipes):
        return dish.name or ', '.join(recipes.mapped('name')) or 'Rätt'

    def _list_values(self, partner):
        Occasion = self._occasions()
        occasions = Occasion.search(Occasion._visible_domain(partner))
        shown = self._shown_recipes(occasions)
        summaries = {
            occasion.id: ', '.join(
                self._dish_title(dish, dish.recipe_ids & shown)
                for dish in occasion.dish_ids)
            for occasion in occasions}
        return {'page_name': 'occasions', 'occasions': occasions, 'summaries': summaries}

    def _page_values(self, partner, occasion):
        shown = self._shown_recipes(occasion)
        dishes = []
        for dish in occasion.dish_ids:
            recipes = dish.recipe_ids & shown
            dishes.append({
                'title': self._dish_title(dish, recipes),
                'recipes': [
                    (recipe, self._table_ratings(recipe, occasion.participant_ids))
                    for recipe in recipes],
            })
        return {
            'page_name': 'occasions',
            'occasion': occasion,
            'dishes': dishes,
            'food_lines': self._food_lines(occasion.food_text, occasion.dish_ids),
            'shown_images': {recipe.id for recipe in shown if recipe._shows_image_to(partner)},
        }

    def _food_lines(self, text, dishes):
        """En punkt per rad. Streck eller punkter som skrivits för hand tas bort.
        Rader som redan står som rätt visas inte en gång till."""
        listed = {(dish.name or '').casefold() for dish in dishes}
        lines = (line.strip().lstrip('-•*').strip() for line in (text or '').splitlines())
        return [line for line in lines if line and line.casefold() not in listed]

    def _table_ratings(self, recipe, participants):
        """[(namn, omdöme)] från dem som satt vid bordet."""
        labels = dict(RATINGS)
        return sorted(
            (rating.partner_id.name, labels[rating.rating])
            for rating in recipe.rating_ids
            if rating.rating and rating.partner_id in participants)
