# -*- coding: utf-8 -*-
import logging

from werkzeug.exceptions import NotFound

from odoo import _, http
from odoo.addons.auth_signup.controllers.main import AuthSignupHome
from odoo.http import request

_logger = logging.getLogger(__name__)


class ClioResetPrivacyHome(AuthSignupHome):
    """Svara likadant på lösenordsåterställning oavsett om kontot finns.

    Odoo-kärnan kastar 'No account found for this login' och visar felet för
    användaren, vilket gör att någon kan kontrollera vilka adresser som
    finns i systemet. Här köas återställningen (se clio.reset.request) och
    användaren ser alltid samma meddelande.
    """

    @http.route()
    def web_auth_signup(self, *args, **kw):
        self._drop_signup_email(kw)
        return super().web_auth_signup(*args, **kw)

    @http.route()
    def web_auth_reset_password(self, *args, **kw):
        self._drop_signup_email(kw)
        qcontext = self.get_auth_signup_qcontext()
        is_request_form = (
            request.httprequest.method == 'POST'
            and not qcontext.get('token')
            and 'error' not in qcontext
        )
        login = (request.params.get('login') or '').strip()
        if not is_request_form or not login:
            return super().web_auth_reset_password(*args, **kw)
        if not qcontext.get('reset_password_enabled'):
            raise NotFound()

        _logger.info(
            'Password reset attempt for <%s> by user <%s> from %s',
            login, request.env.user.login, request.httprequest.remote_addr,
        )
        request.env['clio.reset.request'].sudo()._enqueue(
            login, request.env.context.get('website_id'),
        )
        qcontext['login'] = login
        qcontext['message'] = _(
            'Om adressen finns i systemet har ett meddelande skickats till den.'
        )
        response = request.render('auth_signup.reset_password', qcontext)
        response.headers['X-Frame-Options'] = 'SAMEORIGIN'
        response.headers['Content-Security-Policy'] = "frame-ancestors 'self'"
        return response

    def _drop_signup_email(self, kw):
        """Kärnan skickar ?signup_email= till inloggningen om kontot finns.

        Det sker även med en påhittad token, så parametern tas alltid bort.
        """
        kw.pop('signup_email', None)
        request.params.pop('signup_email', None)
