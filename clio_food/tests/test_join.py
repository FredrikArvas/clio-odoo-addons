import re
from unittest.mock import patch

from odoo import fields
from odoo.tests import HttpCase, new_test_user, tagged

from odoo.addons.mail.models.mail_mail import MailMail


@tagged('post_install', '-at_install')
class TestFoodJoin(HttpCase):

    def setUp(self):
        super().setUp()
        host = self.env['res.partner'].create({'name': 'Vera Värd'})
        self.circle = self.env['clio.food.circle'].create(
            {'name': 'Jul på landet', 'host_ids': [(6, 0, host.ids)]})
        self.token = self.circle._get_invite_token()
        self.join = f'/my/food/join/{self.token}'
        self.sent = []

    def _csrf(self, text):
        return re.search(r'name="csrf_token" value="([^"]+)"', text).group(1)

    def _request(self, email='Ny.Vän@example.com', **extra):
        def send(mails, *args, **kwargs):
            self.sent.extend(str(mail.body_html) for mail in mails)

        data = {'csrf_token': self._csrf(self.url_open(self.join).text),
                'name': 'Ny Vän', 'email': email, **extra}
        with patch.object(MailMail, 'send', send):
            return self.url_open(f'{self.join}/request', data=data)

    def _key(self):
        return re.search(r'/confirm\?key=([^"&]+)', self.sent[-1]).group(1)

    def _users(self):
        return self.env['res.users'].search([('login', '=ilike', 'ny.vän@example.com')])

    def test_visitor_gets_a_form(self):
        page = self.url_open(self.join)
        self.assertIn('Skicka länk', page.text)

    def test_account_is_created_only_after_confirmation(self):
        self.assertIn('Titta i din mejl', self._request().text)
        self.assertFalse(self._users())
        page = self.url_open(f'{self.join}/confirm?key={self._key()}')
        self.assertFalse(self._users())
        self.url_open(f'{self.join}/confirm',
                      data={'csrf_token': self._csrf(page.text), 'key': self._key()})
        self.assertFalse(self._users(), 'Utan ålderskryss skapas inget konto')
        self.url_open(f'{self.join}/confirm', data={
            'csrf_token': self._csrf(page.text), 'key': self._key(), 'adult': '1'})
        user = self._users()
        self.assertTrue(user.share)
        member = self.circle.membership_ids
        self.assertEqual((member.partner_id, member.is_pending), (user.partner_id, False))
        self.assertFalse(member.is_shared)

    def test_used_link_does_not_log_in_again(self):
        self._request()
        key = self._key()
        page = self.url_open(f'{self.join}/confirm?key={key}')
        self.url_open(f'{self.join}/confirm',
                      data={'csrf_token': self._csrf(page.text), 'key': key, 'adult': '1'})
        self.opener.cookies.clear()
        self.assertIn('gäller inte längre', self.url_open(f'{self.join}/confirm?key={key}').text)

    def test_existing_account_gets_a_login_link_and_the_same_answer(self):
        new_test_user(self.env, login='gammal@example.com', groups='base.group_portal')
        self.assertIn('Titta i din mejl', self._request(email='gammal@example.com').text)
        self.assertIn('/web/magic_login/verify', self.sent[-1])
        self.assertNotIn('/confirm?key=', self.sent[-1])

    def test_tampered_key_and_changed_link_create_nothing(self):
        self._request()
        key = self._key()
        self.assertIn('gäller inte längre',
                      self.url_open(f'{self.join}/confirm?key={key}x').text)
        self.circle.invite_token = False
        self.assertEqual(self.url_open(f'{self.join}/confirm?key={key}').status_code, 404)
        self.assertFalse(self._users())

    def test_closed_or_expired_link_is_dead(self):
        yesterday = fields.Date.subtract(self._today(), days=1)
        self.circle.invite_expires = yesterday
        self.assertEqual(self.url_open(self.join).status_code, 404)
        self.circle.invite_expires = False
        self.assertEqual(self.url_open(self.join).status_code, 200)
        self.circle._close_link()
        self.assertEqual(self.url_open(self.join).status_code, 404)
        self.circle.invite_closed = False
        self.assertNotEqual(self.circle._get_invite_token(), self.token)
        self.assertEqual(self.url_open(self.join).status_code, 404)

    def test_daily_limit(self):
        self.env['ir.config_parameter'].set_param(
            'clio_food.signup_mails', f'{self._today()}:30')
        self._request()
        self.assertFalse(self.sent)

    def _today(self):
        return fields.Date.context_today(self.env.ref('base.public_user'))
