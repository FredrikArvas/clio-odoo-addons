"""Var och en sköter sin egen matlista på /my/food.

Portalanvändare har ingen läs- eller skrivrätt på modellerna. Allt går genom
de här rutterna, som använder sudo() men alltid begränsar till den inloggades
egen kontakt. Kontaktens id tas aldrig från anropet.
"""
from odoo import http
from odoo.http import request

from ..models.clio_food_preference import LEVELS

NOTE_MAX_LENGTH = 200


class FoodPortal(http.Controller):

    @http.route('/my/food', type='http', auth='user', website=True, methods=['GET'])
    def food_page(self, **kw):
        partner = self._own_partner()
        items = request.env['clio.food.item'].sudo().search([])
        return request.render('clio_food.portal_food', {
            'page_name': 'food',
            'preferences': partner.food_preference_ids.sorted(lambda p: p.item_id.complete_name),
            'confirmed_date': partner.food_confirmed_date,
            'items': items,
            'levels': LEVELS,
            'level_labels': dict(LEVELS),
            'saved': request.params.get('saved'),
        })

    @http.route('/my/food/add', type='http', auth='user', website=True, methods=['POST'])
    def food_add(self, item_id=None, level=None, note='', **post):
        partner = self._own_partner()
        item = request.env['clio.food.item'].sudo().browse(self._to_int(item_id)).exists()
        if not item or not item.active or level not in dict(LEVELS):
            return request.redirect('/my/food?saved=invalid')
        values = {'level': level, 'note': (note or '').strip()[:NOTE_MAX_LENGTH], 'source': 'self'}
        existing = partner.food_preference_ids.filtered(lambda p: p.item_id == item)
        if existing:
            existing.write(values)
        else:
            request.env['clio.food.preference'].sudo().with_context(
                mail_create_nosubscribe=True).create(
                    dict(values, partner_id=partner.id, item_id=item.id))
        return request.redirect('/my/food?saved=added')

    @http.route('/my/food/delete', type='http', auth='user', website=True, methods=['POST'])
    def food_delete(self, preference_id=None, **post):
        preference = self._own_partner().food_preference_ids.filtered(
            lambda p: p.id == self._to_int(preference_id))
        if not preference:
            return request.not_found()
        preference.unlink()
        return request.redirect('/my/food?saved=deleted')

    @http.route('/my/food/confirm', type='http', auth='user', website=True, methods=['POST'])
    def food_confirm(self, **post):
        self._own_partner().action_food_confirm()
        return request.redirect('/my/food?saved=confirmed')

    @http.route('/my/food/clear', type='http', auth='user', website=True, methods=['POST'])
    def food_clear(self, **post):
        self._own_partner().action_food_clear()
        return request.redirect('/my/food?saved=cleared')

    def _own_partner(self):
        return request.env.user.partner_id.sudo()

    @staticmethod
    def _to_int(value):
        try:
            return int(value)
        except (TypeError, ValueError):
            return 0
