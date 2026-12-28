# -*- coding: utf-8 -*-
import re
from unittest.mock import patch

from odoo.tests.common import HttpCase, tagged

GENERIC_TEXT = 'Om adressen finns i systemet har ett meddelande skickats till den.'
LEAK_TEXTS = ('No account found', 'Multiple accounts', 'Password reset instructions sent')
RESET_URL = '/web/reset_password'
CSRF_PATTERN = r'name="csrf_token" value="([^"]+)"'


@tagged('post_install', '-at_install')
class TestResetPrivacy(HttpCase):

    def setUp(self):
        super().setUp()
        self.env['ir.config_parameter'].sudo().set_param('auth_signup.reset_password', True)
        self.known_login = 'reset_privacy_known@example.com'
        self.env['res.users'].sudo().with_context(no_reset_password=True).create({
            'name': 'Känd Användare',
            'login': self.known_login,
            'email': self.known_login,
        })

    def _post_reset(self, login):
        page = self.url_open(RESET_URL).text
        csrf = re.search(CSRF_PATTERN, page).group(1)
        return self.url_open(RESET_URL, data={'login': login, 'csrf_token': csrf}).text

    def test_known_and_unknown_login_get_same_message(self):
        known = self._post_reset(self.known_login)
        unknown = self._post_reset('reset_privacy_saknas@example.com')
        self.assertIn(GENERIC_TEXT, known)
        self.assertIn(GENERIC_TEXT, unknown)
        for text in LEAK_TEXTS:
            self.assertNotIn(text, known)
            self.assertNotIn(text, unknown)

    def test_failure_inside_reset_is_hidden_from_user(self):
        with patch(
            'odoo.addons.auth_signup.models.res_users.ResUsers.reset_password',
            side_effect=Exception('Could not contact the mail server'),
        ):
            body = self._post_reset(self.known_login)
        self.assertIn(GENERIC_TEXT, body)
        self.assertNotIn('Could not contact the mail server', body)

    def test_reset_disabled_returns_not_found(self):
        self.env['ir.config_parameter'].sudo().set_param('auth_signup.reset_password', False)
        response = self.url_open(RESET_URL)
        self.assertEqual(response.status_code, 404)
