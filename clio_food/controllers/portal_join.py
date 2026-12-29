"""Gå med i ett sällskap via länken, även utan konto.

Kontot skapas först när adressen är bevisad: besökaren får ett mejl med en signerad
länk och bekräftar där. Vägen finns bara för den som har ett sällskaps länk, och den
nya användaren väntar som vanligt på att värden godkänner. Svaret på formuläret är
detsamma vare sig adressen har ett konto eller inte.
"""
import logging

from odoo import fields, http
from odoo.http import request
from odoo.tools import email_normalize, hash_sign, verify_hash_signed

from .portal_circle import FoodCirclePortal

_logger = logging.getLogger(__name__)

SIGNUP_SCOPE = 'clio_food_circle_signup'
SIGNUP_HOURS = 24
LOGIN_HOURS = 0.25
NAME_MAX_LENGTH = 60
# Skydd mot att formuläret används för att skicka mängder av mejl.
MAILS_PER_DAY = 30
MAILS_PARAMETER = 'clio_food.signup_mails'


class FoodJoinPortal(FoodCirclePortal):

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
        name = ' '.join((name or '').split())[:NAME_MAX_LENGTH]
        email = email_normalize(email or '')
        if not name or not email:
            return self._join_page(circle, token, state='invalid')
        if not self._may_send_mail():
            return self._join_page(circle, token, state='busy')
        try:
            self._send_join_mail(circle, token, name, email)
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
        data = verify_hash_signed(request.env(su=True), SIGNUP_SCOPE, key) if key else None
        if not data or data[0] != circle.id or data[1] != token:
            return self._join_page(circle, token, state='expired')
        _circle_id, _token, name, email = data
        # Finns kontot redan är länken förbrukad: den loggar aldrig in någon igen.
        if request.env['res.users']._find_by_login(email):
            return self._join_page(circle, token, state='expired')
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

    def _send_join_mail(self, circle, token, name, email):
        user = request.env['res.users']._find_by_login(email)
        if user:
            # Interna och avstängda konton får ingen länk.
            if user.active and user.share:
                template = request.env.ref('clio_magic_login.email_template_magic_link')
                user._send_magic_link(template, LOGIN_HOURS, f'/my/food/join/{token}')
            return
        key = hash_sign(request.env(su=True), SIGNUP_SCOPE, [circle.id, token, name, email],
                        expiration_hours=SIGNUP_HOURS)
        template = request.env.ref('clio_food.email_template_circle_signup')
        url = f'{circle.get_base_url()}/my/food/join/{token}/confirm?key={key}'
        request.env['res.users']._send_access_mail(
            template, circle.id, {'confirm_url': url}, email_to=email)

    def _may_send_mail(self):
        parameters = request.env['ir.config_parameter'].sudo()
        today = str(fields.Date.context_today(request.env.user))
        day, _sep, count = (parameters.get_param(MAILS_PARAMETER) or '').partition(':')
        sent = int(count) if day == today and count.isdigit() else 0
        if sent >= MAILS_PER_DAY:
            return False
        parameters.set_param(MAILS_PARAMETER, f'{today}:{sent + 1}')
        return True

    def _log_in(self, user):
        request.session['pre_login'] = user.login
        request.session['pre_uid'] = user.id
        request.session.finalize(request.env)
        request.update_env(user=user.id)
        request.env['res.users'].browse(user.id).sudo()._update_last_login()
