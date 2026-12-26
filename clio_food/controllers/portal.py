"""Var och en sköter sin egen matlista på /my/food.

Portalanvändare har ingen läs- eller skrivrätt på modellerna. Allt går genom
de här rutterna, som använder sudo() men alltid begränsar till den inloggades
egen kontakt. Kontaktens id tas aldrig från anropet.
"""
from odoo import http
from odoo.http import request

from ..models.clio_food_preference import LEVELS

NOTE_MAX_LENGTH = 200
NAME_MAX_LENGTH = 60


class FoodPortal(http.Controller):

    @http.route('/my/food', type='http', auth='user', website=True, methods=['GET'])
    def food_page(self, **kw):
        return request.render('clio_food.portal_food', self._food_values(self._own_partner()))

    def _food_values(self, partner):
        items = request.env['clio.food.item'].sudo().search([])
        return {
            'page_name': 'food',
            'preferences': partner.food_preference_ids.sorted(lambda p: p.item_id.complete_name),
            'confirmed_date': partner.food_confirmed_date,
            'items': items,
            'levels': LEVELS,
            'level_labels': dict(LEVELS),
            'partner': partner,
            'memberships': self._memberships(partner),
            'hosted': self._hosted_circles(partner),
            'saved': request.params.get('saved'),
        }

    @http.route('/my/food/add', type='http', auth='user', website=True, methods=['POST'])
    def food_add(self, item_id=None, level=None, note='', new_name='', parent_id=None, **post):
        partner = self._own_partner()
        # Nivån kontrolleras först, så att ett ofullständigt formulär inte skapar födoämnen.
        if level not in dict(LEVELS):
            return request.redirect('/my/food?saved=invalid')
        new_name = ' '.join((new_name or '').split())[:NAME_MAX_LENGTH]
        item = (self._find_or_create_item(new_name, self._to_int(parent_id)) if new_name
                else request.env['clio.food.item'].sudo().browse(self._to_int(item_id)).exists())
        if not item or not item.active:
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

    @http.route('/my/food/circle/share', type='http', auth='user', website=True, methods=['POST'])
    def food_share(self, membership_id=None, share=None, **post):
        membership = self._memberships(self._own_partner()).filtered(
            lambda m: m.id == self._to_int(membership_id))
        if not membership or membership.is_pending:
            return request.not_found()
        is_shared = share == '1'
        membership.write({'is_shared': is_shared} if is_shared
                         else {'is_shared': False, 'shared_date': False})
        return request.redirect('/my/food?saved=sharing')

    @http.route('/my/food/circle/<int:circle_id>', type='http', auth='user', website=True,
                methods=['GET'])
    def food_circle(self, circle_id, **kw):
        partner = self._own_partner()
        circle = request.env['clio.food.circle'].sudo().browse(circle_id).exists()
        if not circle or not circle._can_view_lists(partner):
            return request.not_found()
        approved = circle.membership_ids.filtered(lambda m: not m.is_pending)
        shared = approved.filtered('is_shared').partner_id
        unconfirmed = shared.filtered(lambda p: not p.food_confirmed_date)
        others = approved.partner_id - shared
        is_host = partner in circle.host_ids
        rows = request.env['clio.food.guestlist'].sudo()._summary_values(shared)
        items = request.env['clio.food.item'].sudo()
        return request.render('clio_food.portal_food_circle', {
            'page_name': 'food',
            'circle': circle,
            'sections': [
                (title, [(items.browse(r['item_id']).name, r['guests'])
                         for r in rows if r['section'] == key])
                for key, title in (('excluded', 'Får inte serveras'),
                                   ('avoid', 'Undvik helst'), ('like', 'Gillar'))
            ],
            'unconfirmed': unconfirmed.mapped('name'),
            # Namnen på dem som inte delar känner bara värden till.
            'silent_names': others.mapped('name') if is_host else [],
            'silent_count': len(others),
        })

    def _memberships(self, partner):
        return request.env['clio.food.membership'].sudo().search(
            [('partner_id', '=', partner.id), ('circle_id.active', '=', True)])

    def _hosted_circles(self, partner):
        return request.env['clio.food.circle'].sudo().search([('host_ids', 'in', partner.ids)])

    def _find_or_create_item(self, name, parent_id):
        """Ett befintligt födoämne används hellre än att en dubblett skapas."""
        Item = request.env['clio.food.item'].sudo()
        existing = Item._find_by_name(name)
        if existing:
            return existing
        parent = Item.browse(parent_id).exists()
        return Item.with_context(mail_create_nosubscribe=True).create({
            'name': name, 'parent_id': parent.id, 'is_user_added': True,
            'allergen': parent.allergen,
        })

    def _own_partner(self):
        return request.env.user.partner_id.sudo()

    @staticmethod
    def _to_int(value):
        try:
            return int(value)
        except (TypeError, ValueError):
            return 0
