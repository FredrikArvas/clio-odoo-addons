"""Gå med i ett sällskap via länken, även utan konto.

Själva kontoskapandet ligger i ``clio_magic_login``. Vägen finns bara för den som har
ett sällskaps länk, och den nya användaren väntar som vanligt på att värden godkänner.
"""
import logging

from odoo import http
from odoo.addons.clio_magic_login.controllers.link_signup import LinkSignup
from odoo.http import request

from .portal_circle import FoodCirclePortal

_logger = logging.getLogger(__name__)


class FoodJoinPortal(LinkSignup, FoodCirclePortal):

    signup_scope = 'clio_food_circle_signup'
    signup_template = 'clio_food.email_template_circle_signup'
    mails_parameter = 'clio_food.signup_mails'

    @http.route(auth='public')
    def circle_join(self, token, **post):
        if not request.env.user._is_public():
            return super().circle_join(token, **post)
        circle = self._open_circle(token)
        if not circle:
            return request.not_found()
        return self._join_page(circle, token)

    @http.route('/my/food/join/<string:token>/request', type='http', auth='public',
                website=True, methods=['POST'])
    def circle_join_request(self, token, name='', email='', **post):
        circle = self._open_circle(token)
        if not circle:
            return request.not_found()
        name, email = self._clean_signup(name, email)
        if not name or not email:
            return self._join_page(circle, token, state='invalid')
        if not self._may_send_mail():
            return self._join_page(circle, token, state='busy')
        try:
            self._send_join_mail(circle, token, f'/my/food/join/{token}', name, email)
        except Exception:
            _logger.exception('Mejlet för att gå med i sällskap %s kunde inte skickas', circle.id)
            return self._join_page(circle, token, state='failed')
        return self._join_page(circle, token, state='sent')

    @http.route('/my/food/join/<string:token>/confirm', type='http', auth='public',
                website=True, methods=['GET', 'POST'], readonly=False)
    def circle_join_confirm(self, token, key='', adult=None, **post):
        circle = self._open_circle(token)
        if not circle:
            return request.not_found()
        if not request.env.user._is_public():
            return request.redirect(f'/my/food/join/{token}')
        signup = self._read_signup_key(key, circle, token)
        if not signup:
            return self._join_page(circle, token, state='expired')
        name, email = signup
        # Kontot skapas av ett klick, inte av att ett mejlfilter öppnar länken.
        if request.httprequest.method != 'POST':
            return self._join_page(circle, token, state='confirm', key=key)
        # Åldern intygas här, av den som läst mejlet, inte av den som fyllde i adressen.
        if adult != '1':
            return self._join_page(circle, token, state='confirm', key=key, underage=True)
        # Aldrig extra behörigheter den här vägen; recepten delar administratören ut.
        user = request.env['res.users']._create_portal_user(email, name=name)
        circle.write({'membership_ids': [
            (0, 0, {'partner_id': user.partner_id.id, 'is_pending': True})]})
        self._log_in(user)
        return request.redirect('/my/food?saved=requested')

    def _open_circle(self, token):
        circle = request.env['clio.food.circle'].sudo().search(
            [('invite_token', '=', token)], limit=1)
        return circle if circle and circle._is_open() else None

    def _join_page(self, circle, token, state='form', key=None, underage=False):
        return request.render('clio_food.portal_food_join_public', {
            'page_name': 'food', 'circle': circle, 'token': token,
            'state': state, 'key': key, 'underage': underage,
        })
