import re
from unittest.mock import patch

from odoo.exceptions import AccessError
from odoo.tests import HttpCase, new_test_user, tagged

from odoo.addons.mail.models.mail_mail import MailMail

PASSWORD = 'reco-group-test-pw'


@tagged('post_install', '-at_install', 'clio_reco_web')
class TestRecoGroups(HttpCase):

    def setUp(self):
        super().setUp()
        self.host = self._user('vera', 'Vera Värd')
        self.other = self._user('ove', 'Ove Annan')
        self.group = self.env['clio.reco.group'].create({
            'name': 'Testklubben',
            'host_ids': [(6, 0, self.host.ids)], 'member_ids': [(6, 0, self.host.ids)]})
        self.token = self.group._get_invite_token()
        self.join = f'/my/reco/join/{self.token}'
        self.sent = []

    def _user(self, key, name):
        return new_test_user(self.env, login=f'{key}@grupp.test', name=name,
                             password=PASSWORD, groups='base.group_portal')

    def _csrf(self, text):
        return re.search(r'name="csrf_token" value="([^"]+)"', text).group(1)

    def _post(self, url, page='/my/reco/groups', **data):
        data['csrf_token'] = self._csrf(self.url_open(page).text)
        return self.url_open(url, data=data)

    def _capture(self):
        def send(mails, *args, **kwargs):
            self.sent.extend(str(mail.body_html) for mail in mails)

        return patch.object(MailMail, 'send', send)

    def _key(self):
        return re.search(r'/confirm\?key=([^"&]+)', self.sent[-1]).group(1)

    def test_create_group_makes_creator_host_and_member(self):
        self.authenticate(self.other.login, PASSWORD)
        response = self._post('/my/reco/groups/new', name='Familjen Test', kind='family')
        group = self.env['clio.reco.group'].search([('name', '=', 'Familjen Test')])
        self.assertEqual((group.host_ids, group.member_ids), (self.other, self.other))
        self.assertIn('/my/reco/join/', response.text)

    def test_new_account_waits_outside_the_group(self):
        with self._capture():
            self._post(f'{self.join}/request', page=self.join,
                       name='Ny Vän', email='ny.vän@example.com')
        login = [('login', '=', 'ny.vän@example.com')]
        self.assertFalse(self.env['res.users'].search(login))
        page = self.url_open(f'{self.join}/confirm?key={self._key()}')
        data = {'csrf_token': self._csrf(page.text), 'key': self._key()}
        self.url_open(f'{self.join}/confirm', data=data)
        self.assertFalse(self.env['res.users'].search(login), 'Utan ålderskryss inget konto')
        self.url_open(f'{self.join}/confirm', data=dict(data, adult='1'))
        user = self.env['res.users'].search(login)
        self.assertTrue(user.share)
        self.assertEqual(self.group.pending_ids, user)
        self.assertEqual(self.group.member_ids, self.host)
        self.assertNotIn(user, self.env['clio.reco.group']._comparable_users(self.host))

    def test_logged_in_user_asks_and_host_approves(self):
        self.authenticate(self.other.login, PASSWORD)
        self._post(self.join, page=self.join)
        self.assertEqual(self.group.pending_ids, self.other)
        self.authenticate(self.host.login, PASSWORD)
        manage = f'/my/reco/group/{self.group.id}'
        self._post(f'{manage}/member', page=manage,
                   user_id=str(self.other.id), action='approve')
        self.assertFalse(self.group.pending_ids)
        self.assertIn(self.other, self.group.member_ids)

    def test_only_the_host_manages(self):
        self.group.member_ids = [(4, self.other.id)]
        self.authenticate(self.other.login, PASSWORD)
        manage = f'/my/reco/group/{self.group.id}'
        self.assertEqual(self.url_open(manage).status_code, 404)
        for url in (f'{manage}/member', f'{manage}/newlink', f'{manage}/close'):
            response = self._post(url, user_id=str(self.host.id), action='remove')
            self.assertEqual(response.status_code, 404, url)
        self.assertTrue(self.group.active)
        self.assertIn(self.host, self.group.member_ids)

    def test_member_can_leave_but_host_cannot(self):
        self.group.member_ids = [(4, self.other.id)]
        self.authenticate(self.host.login, PASSWORD)
        response = self._post('/my/reco/groups/leave', group_id=str(self.group.id))
        self.assertEqual(response.status_code, 404)
        self.authenticate(self.other.login, PASSWORD)
        self._post('/my/reco/groups/leave', group_id=str(self.group.id))
        self.assertEqual(self.group.member_ids, self.host)

    def test_new_and_closed_link_stop_working(self):
        self.authenticate(self.host.login, PASSWORD)
        manage = f'/my/reco/group/{self.group.id}'
        self._post(f'{manage}/newlink', page=manage)
        self.assertEqual(self.url_open(self.join).status_code, 404)
        link = f'/my/reco/join/{self.group._get_invite_token()}'
        self._post(f'{manage}/close', page=manage)
        self.assertFalse(self.group.active)
        self.assertEqual(self.url_open(link).status_code, 404)

    def test_administrator_invites_from_the_contact_card(self):
        partner = self.env['res.partner'].create(
            {'name': 'Bo Bjuden', 'email': 'bo.bjuden@example.com'})
        with self._capture():
            partner.action_reco_invite()
            partner.action_reco_invite()
        self.assertTrue(partner.user_ids.share)
        self.assertEqual(len(partner.user_ids), 1)
        self.assertIn('redirect=/my/reco', self.sent[-1])

    def test_invite_button_is_on_card_and_person_form(self):
        partners = self.env['res.partner'].with_user(self.env.ref('base.user_admin'))
        for xmlid in ('base.view_partner_form', 'clio_reco_web.view_clio_reco_person_form'):
            view = self.env.ref(xmlid)
            self.assertIn('action_reco_invite', partners.get_view(view.id, 'form')['arch'])
        action = self.env.ref('clio_reco_web.action_reco_invite_contacts')
        self.assertIn(self.env.ref('clio_reco_web.view_clio_reco_person_form'),
                      action.view_ids.view_id)

    def test_portal_user_cannot_invite_from_the_card(self):
        with self.assertRaises(AccessError):
            self.other.partner_id.with_user(self.host).action_reco_invite()
