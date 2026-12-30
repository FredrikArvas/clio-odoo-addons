import re
from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests.common import HttpCase, new_test_user, tagged

from odoo.addons.mail.models.mail_mail import MailMail


@tagged('post_install', '-at_install')
class TestFoodInvite(HttpCase):

    def setUp(self):
        super().setUp()
        self.anna = self.env['res.partner'].create(
            {'name': 'Anna Gäst', 'email': 'Anna.Gast@example.com'})

    def _invite(self):
        sent = []

        def send(mails, *args, **kwargs):
            sent.extend(str(mail.body_html) for mail in mails)

        with patch.object(MailMail, 'send', send):
            self.anna.action_food_invite()
        self.assertEqual(len(sent), 1)
        return sent[0]

    def _link(self, body):
        self.assertNotIn('{{', body)
        return re.search(r'/web/magic_login/verify\?token=[^"]+', body).group(0).replace('&amp;', '&')

    def test_creates_portal_user_with_recipe_group(self):
        self._invite()
        user = self.anna.user_ids
        self.assertEqual(user.login, 'anna.gast@example.com')
        self.assertTrue(user.share)
        self.assertTrue(user.has_group('base.group_portal'))
        self.assertTrue(user.has_group('clio_food_recipe.group_clio_food_recipe_portal'))
        self.assertFalse(user.has_group('base.group_user'))

    def test_link_logs_in_once(self):
        link = self._link(self._invite())
        page = self.url_open(link)
        csrf = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
        token = re.search(r'name="token" value="([^"]+)"', page.text).group(1)
        first = self.url_open('/web/magic_login/verify', data={
            'csrf_token': csrf, 'token': token, 'redirect': '/my/food'})
        self.assertIn('/my/food', first.url)
        self.opener.cookies.clear()
        second = self.url_open(link)
        self.assertIn('/web/login', second.url)

    def test_inviting_again_reuses_the_account(self):
        self._invite()
        user = self.anna.user_ids
        self._invite()
        self.assertEqual(self.anna.user_ids, user)

    def test_refusals_create_nothing(self):
        self.anna.email = False
        with self.assertRaises(UserError):
            self.anna.action_food_invite()
        new_test_user(self.env, login='tagen@example.com')
        self.anna.email = 'tagen@example.com'
        with self.assertRaises(UserError):
            self.anna.action_food_invite()
        self.assertFalse(self.anna.user_ids)

    def test_button_is_on_both_forms(self):
        partners = self.env['res.partner'].with_user(self.env.ref('base.user_admin'))
        for view in (self.env.ref('clio_food.view_clio_food_person_form').id, None):
            self.assertIn('action_food_invite', partners.get_view(view, 'form')['arch'])
        card = partners.get_view(self.env.ref('base.view_partner_form').id, 'form')['arch']
        self.assertIn('Bjud in till Matrådgivaren', card)

    def test_only_system_administrators(self):
        cook = new_test_user(self.env, login='food.cook', groups='clio_food.group_clio_food_user')
        with self.assertRaises(AccessError):
            self.anna.with_user(cook).action_food_invite()
