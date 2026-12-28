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
    finns i systemet. Här körs återställningen internt, felen loggas på
    servern och användaren ser alltid samma meddelande.
    """

    @http.route()
    def web_auth_reset_password(self, *args, **kw):
        qcontext = self.get_auth_signup_qcontext()
        is_request_form = (
            request.httprequest.method == 'POST'
            and not qcontext.get('token')
            and 'error' not in qcontext
        )
        if not is_request_form:
            return super().web_auth_reset_password(*args, **kw)
        if not qcontext.get('reset_password_enabled'):
            raise NotFound()

        login = (request.params.get('login') or '').strip()
        if not login:
            return super().web_auth_reset_password(*args, **kw)

        try:
            request.env['res.users'].sudo().reset_password(login)
        except Exception:
            _logger.warning(
                'clio_reset_privacy: återställning misslyckades för "%s"',
                login, exc_info=True,
            )
        qcontext['login'] = login
        qcontext['message'] = _(
            'Om adressen finns i systemet har ett meddelande skickats till den.'
        )
        return request.render('auth_signup.reset_password', qcontext)
