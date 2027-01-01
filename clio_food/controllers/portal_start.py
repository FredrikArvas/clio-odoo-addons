"""Guiden /my/food/start: den nya medlemmen fyller i sin matlista steg för steg.

Samma regler som på /my/food (``_set_level``, samtycket och den egna delningen).
Guiden bekräftar inte något och delar inget utan personens eget klick.
"""
from odoo import fields, http
from odoo.http import request

from .portal import FoodPortal

# (xml-id i clio_food). Saknas posten i databasen hoppas den över.
ALLERGY_ITEMS = (
    'item_nuts', 'item_peanut', 'item_gluten', 'item_milk', 'item_lactose', 'item_eggs',
    'item_fish', 'item_crustaceans', 'item_molluscs', 'item_soy', 'item_sesame',
    'item_celery', 'item_mustard', 'item_lupin',
)
DISLIKE_ITEMS = (
    'item_coriander', 'item_olives', 'item_mushroom', 'item_garlic', 'item_chili',
    'item_alcohol',
)
ALLERGY_LEVELS = ('allergy', 'intolerance', 'avoid')
STEPS = ('consent', 'allergy', 'dislike', 'confirm')


class FoodStartPortal(FoodPortal):

    def _start_done(self):
        """(adress, knapptext) efter sista steget. Receptmodulen byter till betygen."""
        return '/my/food', 'se min matlista'

    @http.route('/my/food/start', type='http', auth='user', website=True, methods=['GET'])
    def food_start(self, step=None, circle=None, **kw):
        partner = self._own_partner()
        if step not in STEPS:
            step = 'allergy' if partner.food_consent_date else 'consent'
        if step == 'allergy' and not partner.food_consent_date:
            step = 'consent'
        return self._start_page(step, circle)

    @http.route('/my/food/start/consent', type='http', auth='user', website=True,
                methods=['POST'])
    def food_start_consent(self, accept=None, circle=None, **post):
        if accept != '1':
            return self._start_redirect('consent', circle)
        self._own_partner()._food_give_consent()
        return self._start_redirect('allergy', circle)

    @http.route('/my/food/start/allergy', type='http', auth='user', website=True,
                methods=['POST'])
    def food_start_allergy(self, circle=None, confirm_lower=None, **post):
        partner = self._own_partner()
        if not partner.food_consent_date:
            return self._start_redirect('consent', circle)
        chosen, unconfirmed = {}, []
        for item in self._start_items(ALLERGY_ITEMS):
            level = post.get(f'level_{item.id}', '')
            if level and level not in ALLERGY_LEVELS:
                continue
            chosen[item.id] = level
            current = self._own_level(partner, item)
            # Gillar, ogillar och tål styrs på hela listan och rörs inte av ett tomt val.
            if level == current or (not level and current not in ALLERGY_LEVELS):
                continue
            if item._set_level(partner, level or False,
                               confirmed=confirm_lower == '1') == 'confirm':
                unconfirmed.append(item.name)
        if unconfirmed:
            return self._start_page('allergy', circle, chosen=chosen, unconfirmed=unconfirmed)
        return self._start_redirect('dislike', circle)

    @http.route('/my/food/start/dislike', type='http', auth='user', website=True,
                methods=['POST'])
    def food_start_dislike(self, circle=None, **post):
        partner = self._own_partner()
        checked = {self._to_int(v) for v in request.httprequest.form.getlist('dislike')}
        for item in self._start_items(DISLIKE_ITEMS):
            current = self._own_level(partner, item)
            if item.id in checked and not current:
                item._set_level(partner, 'dislike')
            elif item.id not in checked and current == 'dislike':
                item._set_level(partner, False)
        return self._start_redirect('confirm', circle)

    @http.route('/my/food/start/finish', type='http', auth='user', website=True,
                methods=['POST'])
    def food_start_finish(self, circle=None, share=None, **post):
        partner = self._own_partner()
        membership = self._start_membership(partner, circle)
        if share == '1' and membership:
            membership.write({'is_shared': True})
        if partner.food_consent_date:
            partner.action_food_confirm()
        partner.food_start_date = fields.Date.context_today(partner)
        return request.redirect(self._start_done()[0])

    def _start_page(self, step, circle, chosen=None, unconfirmed=None):
        partner = self._own_partner()
        membership = self._start_membership(partner, circle)
        values = {
            'page_name': 'food',
            'step': step,
            'step_number': STEPS.index(step) + 1,
            'step_count': len(STEPS),
            'partner': partner,
            'membership': membership,
            'circle_id': membership.circle_id.id if membership else '',
            'consent_date': partner.food_consent_date,
            'unconfirmed': unconfirmed,
            'done_label': self._start_done()[1],
        }
        if step == 'allergy':
            values['rows'] = [
                (item, (chosen or {}).get(item.id, self._own_level(partner, item)))
                for item in self._start_items(ALLERGY_ITEMS)]
        elif step == 'dislike':
            # Det som redan har en annan nivå visas inte, så att det inte skrivs över.
            values['rows'] = [
                (item, self._own_level(partner, item))
                for item in self._start_items(DISLIKE_ITEMS)
                if self._own_level(partner, item) in ('', 'dislike')]
        elif step == 'confirm':
            preferences = partner.food_preference_ids.filtered(lambda p: p.level != 'neutral')
            values['summary'] = [
                (label, names) for level, label in (
                    ('allergy', 'Allergi'), ('intolerance', 'Intolerans'),
                    ('avoid', 'Äter inte'), ('dislike', 'Ogillar'))
                if (names := preferences.filtered(
                    lambda p: p.level == level).item_id.mapped('name'))]
        return request.render('clio_food.portal_food_start', values)

    def _start_membership(self, partner, circle):
        """Det egna, godkända medlemskapet i sällskapet, annars det senaste."""
        own = self._memberships(partner).filtered(
            lambda m: not m.is_pending and m.circle_id._is_open())
        wanted = own.filtered(lambda m: m.circle_id.id == self._to_int(circle))
        return wanted or own.sorted('id')[-1:]

    def _start_redirect(self, step, circle):
        suffix = f'&circle={self._to_int(circle)}' if self._to_int(circle) else ''
        return request.redirect(f'/my/food/start?step={step}{suffix}')

    def _start_items(self, names):
        found = request.env['clio.food.item'].sudo()
        for name in names:
            item = request.env.ref(f'clio_food.{name}', raise_if_not_found=False)
            if item and item.sudo().active:
                found |= item.sudo()
        return found

    @staticmethod
    def _own_level(partner, item):
        return partner.food_preference_ids.filtered(lambda p: p.item_id == item).level or ''
