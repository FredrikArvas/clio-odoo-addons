# -*- coding: utf-8 -*-
import logging

from werkzeug.exceptions import NotFound

from odoo import _, http
from odoo.addons.auth_signup.controllers.main import AuthSignupHome
from odoo.http import request

_logger = logging.getLogger(__name__)


class ClioResetPrivacyHome(AuthSignupHome):
    """Answer password reset requests the same way whether the account exists.

    Odoo core raises 'No account found for this login' and shows it to the
    visitor, which lets anyone check which addresses are registered. Here the
    reset is queued (see clio.reset.request) and the visitor always gets the
    same message.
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
            'If the address is registered, a message has been sent to it.'
        )
        response = request.render('auth_signup.reset_password', qcontext)
        response.headers['X-Frame-Options'] = 'SAMEORIGIN'
        response.headers['Content-Security-Policy'] = "frame-ancestors 'self'"
        return response

    def _drop_signup_email(self, kw):
        """Core redirects ?signup_email= to the login page if the account exists.

        This happens even with a made-up token, so the parameter is always dropped.
        """
        kw.pop('signup_email', None)
        request.params.pop('signup_email', None)
