"""Egna sällskap i portalen.

Den som skapar ett sällskap blir värd. Andra går med via en inbjudningslänk och
blir medlemmar direkt. Värden kan stänga länken, ge den ett slutdatum och ta bort medlemmar. Inga kontakter kan sökas fram.
Alla rutter använder sudo() och kontrollerar själva att den inloggade får göra det.
"""
from odoo import fields, http
from odoo.http import request

from .portal import FoodPortal

CIRCLE_NAME_MAX_LENGTH = 60
VISIBILITIES = ('hosts', 'members')


class FoodCirclePortal(FoodPortal):

    @http.route('/my/food/circle/<int:circle_id>/discussion', type='http', auth='user',
                website=True, methods=['POST'])
    def circle_discussion(self, circle_id, **post):
        circle = request.env['clio.food.circle'].sudo().browse(circle_id).exists()
        if not circle or not circle.active \
                or self._own_partner() not in circle._discussion_partners():
            return request.not_found()
        return request.redirect(f'/discuss/channel/{circle._ensure_discussion().id}')

    @http.route('/my/food/circles', type='http', auth='user', website=True, methods=['GET'])
    def circle_list(self, **kw):
        partner = self._own_partner()
        return request.render('clio_food.portal_food_circles', {
            'page_name': 'food',
            'partner': partner,
            'memberships': self._memberships(partner),
            'hosted': self._hosted_circles(partner),
            'saved': request.params.get('saved'),
        })

    @http.route('/my/food/circle/new', type='http', auth='user', website=True, methods=['POST'])
    def circle_new(self, **post):
        values = self._circle_values(**post)
        if not values:
            return request.redirect('/my/food?saved=invalid')
        values['host_ids'] = [(6, 0, self._own_partner().ids)]
        circle = request.env['clio.food.circle'].sudo().with_context(
            mail_create_nosubscribe=True).create(values)
        circle.write({'membership_ids': [(0, 0, {'partner_id': self._own_partner().id})]})
        return request.redirect(f'/my/food/circle/{circle.id}/manage')

    @http.route('/my/food/circle/<int:circle_id>/manage', type='http', auth='user',
                website=True, methods=['GET'])
    def circle_manage(self, circle_id, **kw):
        circle = self._hosted(circle_id)
        if not circle:
            return request.not_found()
        base_url = request.httprequest.host_url.rstrip('/')
        return request.render('clio_food.portal_food_circle_manage', {
            'page_name': 'food',
            'circle': circle,
            'partner': self._own_partner(),
            'invite_url': None if circle.invite_closed
            else f'{base_url}/my/food/join/{circle._get_invite_token()}',
            'link_expired': not circle.invite_closed and not circle._link_is_open(),
            'saved': request.params.get('saved'),
        })

    @http.route('/my/food/circle/<int:circle_id>/update', type='http', auth='user',
                website=True, methods=['POST'])
    def circle_update(self, circle_id, **post):
        circle = self._hosted(circle_id)
        if not circle:
            return request.not_found()
        values = self._circle_values(**post)
        if values:
            circle.write(values)
        saved = 'yes' if values else 'invalid'
        return request.redirect(f'/my/food/circle/{circle.id}/manage?saved={saved}')

    @http.route('/my/food/circle/<int:circle_id>/member', type='http', auth='user',
                website=True, methods=['POST'])
    def circle_member(self, circle_id, membership_id=None, action=None, **post):
        circle = self._hosted(circle_id)
        member = circle and circle.membership_ids.filtered(
            lambda m: m.id == self._to_int(membership_id))
        if not member or action not in ('approve', 'remove'):
            return request.not_found()
        if action == 'approve':
            member.write({'is_pending': False})
        else:
            member.unlink()
        return request.redirect(f'/my/food/circle/{circle.id}/manage?saved=yes')

    @http.route('/my/food/circle/<int:circle_id>/newlink', type='http', auth='user',
                website=True, methods=['POST'])
    def circle_new_link(self, circle_id, **post):
        circle = self._hosted(circle_id)
        if not circle:
            return request.not_found()
        circle.invite_token = False
        return request.redirect(f'/my/food/circle/{circle.id}/manage?saved=yes')

    @http.route('/my/food/circle/<int:circle_id>/link', type='http', auth='user',
                website=True, methods=['POST'])
    def circle_link(self, circle_id, action=None, expires='', **post):
        circle = self._hosted(circle_id)
        if not circle or action not in ('close', 'open', 'expires'):
            return request.not_found()
        saved = 'yes'
        if action == 'close':
            circle._close_link()
        elif action == 'open':
            circle.write({'invite_closed': False, 'invite_expires': False})
        else:
            try:
                circle.invite_expires = fields.Date.to_date(expires) if expires else False
            except ValueError:
                saved = 'invalid'
        return request.redirect(f'/my/food/circle/{circle.id}/manage?saved={saved}')

    @http.route('/my/food/circle/<int:circle_id>/delete', type='http', auth='user',
                website=True, methods=['POST'])
    def circle_delete(self, circle_id, **post):
        circle = self._hosted(circle_id)
        if not circle:
            return request.not_found()
        circle.unlink()
        return request.redirect('/my/food/circles?saved=deleted')

    @http.route('/my/food/circle/leave', type='http', auth='user', website=True,
                methods=['POST'])
    def circle_leave(self, membership_id=None, **post):
        membership = self._memberships(self._own_partner()).filtered(
            lambda m: m.id == self._to_int(membership_id))
        if not membership:
            return request.not_found()
        membership.unlink()
        return request.redirect('/my/food/circles?saved=left')

    @http.route('/my/food/join/<string:token>', type='http', auth='user', website=True,
                methods=['GET', 'POST'])
    def circle_join(self, token, **post):
        circle = request.env['clio.food.circle'].sudo().search(
            [('invite_token', '=', token)], limit=1)
        if not circle or not circle._link_is_open():
            return request.not_found()
        partner = self._own_partner()
        is_member = partner in circle.membership_ids.partner_id
        if request.httprequest.method == 'POST' and not is_member:
            circle.write({'membership_ids': [(0, 0, {'partner_id': partner.id})]})
            return request.redirect(f'/my/food/start?circle={circle.id}')
        return request.render('clio_food.portal_food_join', {
            'page_name': 'food', 'circle': circle, 'token': token, 'is_member': is_member,
        })

    def _hosted(self, circle_id):
        """Sällskapet om den inloggade är värd för det, annars tomt."""
        circle = request.env['clio.food.circle'].sudo().browse(circle_id).exists()
        return circle if circle and self._own_partner() in circle.host_ids else None

    def _circle_values(self, name='', visibility='hosts', end_date='', **ignored):
        name = ' '.join((name or '').split())[:CIRCLE_NAME_MAX_LENGTH]
        if not name or visibility not in VISIBILITIES:
            return None
        try:
            end = fields.Date.to_date(end_date) if end_date else False
        except ValueError:
            return None
        return {'name': name, 'visibility': visibility, 'end_date': end}
