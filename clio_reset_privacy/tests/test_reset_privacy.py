# -*- coding: utf-8 -*-
import re
from unittest.mock import patch

from odoo.tests.common import HttpCase, tagged

GENERIC_TEXT = 'If the address is registered, a message has been sent to it.'
SWEDISH_TEXT = 'Om adressen finns i systemet har ett meddelande skickats till den.'
LEAK_TEXTS = ('No account found', 'Multiple accounts', 'Password reset instructions sent')
RESET_URL = '/web/reset_password'
CSRF_PATTERN = r'name="csrf_token" value="([^"]+)"'
RESET_METHOD = 'odoo.addons.auth_signup.models.res_users.ResUsers.reset_password'


@tagged('post_install', '-at_install')
class TestResetPrivacy(HttpCase):

    def setUp(self):
        super().setUp()
        self.env['ir.config_parameter'].sudo().set_param('auth_signup.reset_password', True)
        self.known_login = 'reset_privacy_known@example.com'
        self.unknown_login = 'reset_privacy_missing@example.com'
        self.env['res.users'].sudo().with_context(no_reset_password=True).create({
            'name': 'Known User',
            'login': self.known_login,
            'email': self.known_login,
        })
        self.queue = self.env['clio.reset.request'].sudo()
        self.queue.search([]).unlink()

    def _csrf(self):
        return re.search(CSRF_PATTERN, self.url_open(RESET_URL).text).group(1)

    def _post_reset(self, login):
        return self.url_open(RESET_URL, data={'login': login, 'csrf_token': self._csrf()})

    def _run_cron(self):
        with patch.object(self.env.cr, 'commit'):
            self.queue._cron_process()

    def test_request_only_queues_for_known_and_unknown_login(self):
        with patch(RESET_METHOD) as reset:
            for login in (self.known_login, self.unknown_login):
                body = self._post_reset(login).text
                self.assertIn(GENERIC_TEXT, body)
                for text in LEAK_TEXTS:
                    self.assertNotIn(text, body)
        reset.assert_not_called()
        self.assertEqual(
            self.queue.search([]).mapped('login'),
            [self.known_login, self.unknown_login],
        )

    def test_cron_resets_password_and_empties_queue(self):
        self._post_reset(self.known_login)
        with self.assertLogs('odoo.addons.auth_signup.models.res_users', 'INFO') as logs:
            self._run_cron()
        self.assertIn('Password reset email sent', '\n'.join(logs.output))
        self.assertFalse(self.queue.search([]))

    def test_cron_logs_failure_and_continues(self):
        self._post_reset(self.unknown_login)
        self._post_reset(self.known_login)
        with patch(RESET_METHOD, side_effect=[Exception('boom'), None]) as reset, \
                self.assertLogs('odoo.addons.clio_reset_privacy', 'WARNING'):
            self._run_cron()
        self.assertEqual(reset.call_count, 2)
        self.assertFalse(self.queue.search([]))

    def test_attempt_is_logged_with_address(self):
        with self.assertLogs('odoo.addons.clio_reset_privacy', 'INFO') as logs:
            self._post_reset(self.unknown_login)
        self.assertIn(self.unknown_login, logs.output[0])
        self.assertIn('127.0.0.1', logs.output[0])

    def test_response_cannot_be_framed(self):
        headers = self._post_reset(self.known_login).headers
        self.assertEqual(headers['X-Frame-Options'], 'SAMEORIGIN')
        self.assertEqual(headers['Content-Security-Policy'], "frame-ancestors 'self'")

    def test_signup_email_does_not_redirect_for_existing_account(self):
        user = self.env['res.users'].sudo().search([('login', '=', self.known_login)])
        # core only redirects for accounts that have logged in
        self.env['res.users.log'].with_user(user).sudo().create({})
        user.invalidate_recordset(['state'])
        for path in (RESET_URL, RESET_URL + '?token=fel', '/web/signup?token=fel'):
            separator = '&' if '?' in path else '?'
            response = self.url_open(
                f'{path}{separator}signup_email={self.known_login}', allow_redirects=False,
            )
            self.assertEqual(response.status_code, 200, path)

    def test_reset_disabled_returns_not_found_on_post(self):
        token = self._csrf()
        self.env['ir.config_parameter'].sudo().set_param('auth_signup.reset_password', False)
        response = self.url_open(RESET_URL, data={'login': self.known_login, 'csrf_token': token})
        self.assertEqual(response.status_code, 404)
        self.assertFalse(self.queue.search([]))

    def test_message_is_translated_to_swedish(self):
        self.env['res.lang']._activate_lang('sv_SE')
        self.env['ir.module.module']._load_module_terms(['clio_reset_privacy'], ['sv_SE'])
        if 'website' in self.env:  # the website decides which languages visitors get
            swedish = self.env['res.lang']._lang_get('sv_SE')
            self.env['website'].search([]).write(
                {'language_ids': [(6, 0, swedish.ids)], 'default_lang_id': swedish.id})
        headers = {'Accept-Language': 'sv-SE'}
        page = self.url_open(RESET_URL, headers=headers).text
        csrf = re.search(CSRF_PATTERN, page).group(1)
        response = self.url_open(
            RESET_URL, data={'login': self.unknown_login, 'csrf_token': csrf}, headers=headers,
        )
        self.assertIn(SWEDISH_TEXT, response.text)
