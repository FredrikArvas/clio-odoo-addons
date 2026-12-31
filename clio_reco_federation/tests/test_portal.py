import re

from odoo.tests import HttpCase, tagged

PASSWORD = 'federation-test-pw'


@tagged('post_install', '-at_install', 'clio_reco_federation')
class TestFederationPortal(HttpCase):

    def setUp(self):
        super().setUp()
        self.anna = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Anna Delning', 'login': 'anna@portal.test', 'password': PASSWORD,
            'group_ids': [(6, 0, self.env.ref('base.group_portal').ids)]})
        self.env['clio.reco.federation.peer'].search([]).active = False
        self.authenticate(self.anna.login, PASSWORD)

    def _peer(self, name='Provrådgivaren'):
        return self.env['clio.reco.federation.peer'].create(
            {'name': name, 'operator': 'Provbolaget'})

    def _profile(self):
        return self.url_open('/my/reco/profile').text

    def _post(self, url, data):
        token = re.search(r'name="csrf_token" value="([^"]+)"', self._profile()).group(1)
        response = self.url_open(url, data=dict(data, csrf_token=token))
        self.assertEqual(response.status_code, 200)
        self.env.invalidate_all()
        return response.text

    def test_nothing_is_shown_without_recipients(self):
        self.assertNotIn('Dela med andra', self._profile())

    def test_off_from_start_and_no_id_by_looking(self):
        self._peer()
        text = self._profile()
        self.assertIn('Provrådgivaren', text)
        self.assertNotIn('Din kod', text)
        self.assertFalse(self.anna.reco_federation_uid)

    def test_yes_and_no(self):
        peer = self._peer()
        text = self._post('/my/reco/federation', {'share': '1', 'peer': str(peer.id)})
        self.assertIn('Ditt val om delning är sparat', text)
        self.assertIn('Din kod', text)
        self.assertEqual(self.anna._reco_federation_recipients(), peer)
        self.assertTrue(self.anna.reco_federation_consent_date)
        self._post('/my/reco/federation', {'peer': str(peer.id)})
        self.assertFalse(self.anna._reco_federation_recipients())

    def test_only_peers_shown_in_the_form_are_approved(self):
        shown = self._peer()
        self._peer('Tillkom sedan')
        text = self._post('/my/reco/federation', {'share': '1', 'peer': str(shown.id)})
        self.assertEqual(self.anna._reco_federation_recipients(), shown)
        self.assertIn('Nya mottagare har tillkommit', text)

    def test_opted_out_is_told_why_nothing_is_shared(self):
        peer = self._peer()
        self.anna.reco_is_opted_out = True
        text = self._post('/my/reco/federation', {'share': '1', 'peer': str(peer.id)})
        self.assertIn('Inget delas så länge', text)
        self.assertFalse(self.anna._reco_federation_recipients())

    def test_link_with_code(self):
        self._peer()
        text = self._post('/my/reco/federation/link', {'code': '0123' * 8})
        self.assertIn('Kontona är kopplade', text)
        self.assertEqual(self.anna._reco_federation_code(), '-'.join(['0123'] * 8))
        self.assertIn('Koden gick inte', self._post('/my/reco/federation/link', {'code': 'fel'}))

    def test_privacy_page_mentions_sharing(self):
        self.assertIn('Andra Rådgivare:', self.url_open('/my/reco/privacy').text)
