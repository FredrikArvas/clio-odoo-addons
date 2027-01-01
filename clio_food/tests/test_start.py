import re

from odoo.tests import HttpCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestFoodStart(HttpCase):

    def setUp(self):
        super().setUp()
        self.user = new_test_user(
            self.env, login='ny.gast', password='ny.gast-losenord', groups='base.group_portal')
        host = self.env['res.partner'].create({'name': 'Vera Värd'})
        self.circle = self.env['clio.food.circle'].create(
            {'name': 'Möhippan', 'host_ids': [(6, 0, host.ids)],
             'membership_ids': [(0, 0, {'partner_id': self.user.partner_id.id})]})
        self.nuts = self.env.ref('clio_food.item_nuts')
        self.olives = self.env.ref('clio_food.item_olives')
        self.authenticate('ny.gast', 'ny.gast-losenord')

    def _post(self, url, **data):
        page = self.url_open('/my/food/start').text
        data['csrf_token'] = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
        response = self.url_open(url, data=data)
        self.env.invalidate_all()
        return response

    def _level(self, item):
        return self.user.partner_id.food_preference_ids.filtered(
            lambda p: p.item_id == item).level

    def _membership(self):
        return self.circle.membership_ids

    def test_no_allergy_without_consent(self):
        self.assertIn('Får vi spara preferenser om allergier?', self.url_open('/my/food/start?step=allergy').text)
        self._post('/my/food/start/allergy', **{f'level_{self.nuts.id}': 'allergy'})
        self.assertFalse(self._level(self.nuts))

    def test_whole_guide_shares_only_when_chosen(self):
        self._post('/my/food/start/consent', accept='1')
        self._post('/my/food/start/allergy', **{f'level_{self.nuts.id}': 'allergy'})
        self._post('/my/food/start/dislike', dislike=str(self.olives.id))
        self.assertEqual((self._level(self.nuts), self._level(self.olives)),
                         ('allergy', 'dislike'))
        self.assertIn('Möhippan', self.url_open('/my/food/start?step=confirm').text)
        self._post('/my/food/start/finish', circle=str(self.circle.id))
        self.assertTrue(self.user.partner_id.food_confirmed_date)
        self.assertTrue(self.user.partner_id.food_start_date)
        self.assertFalse(self._membership().is_shared)
        self._post('/my/food/start/finish', circle=str(self.circle.id), share='1')
        self.assertTrue(self._membership().is_shared)

    def test_removing_an_allergy_needs_confirmation(self):
        self._post('/my/food/start/consent', accept='1')
        self._post('/my/food/start/allergy', **{f'level_{self.nuts.id}': 'allergy'})
        page = self._post('/my/food/start/allergy', **{f'level_{self.nuts.id}': ''})
        self.assertIn('Skyddet blir svagare', page.text)
        self.assertEqual(self._level(self.nuts), 'allergy')
        self._post('/my/food/start/allergy', confirm_lower='1', **{f'level_{self.nuts.id}': ''})
        self.assertFalse(self._level(self.nuts))

    def test_cannot_share_in_someone_elses_circle(self):
        other = self.env['clio.food.circle'].create(
            {'name': 'Annat', 'membership_ids': [(0, 0, {
                'partner_id': self.env['res.partner'].create({'name': 'Någon'}).id})]})
        self._post('/my/food/start/finish', circle=str(other.id), share='1')
        self.assertFalse(other.membership_ids.is_shared)

    def test_circle_page_gives_the_host_the_link(self):
        self.circle.host_ids = self.user.partner_id
        page = self.url_open('/my/food/circles').text
        self.assertIn(f'/my/food/join/{self.circle._get_invite_token()}', page)
        self.assertIn('Kopiera länk', page)
        self.circle._close_link()
        self.assertNotIn('Kopiera länk', self.url_open('/my/food/circles').text)

    def test_backoffice_link_follows_open_and_closed(self):
        self.assertFalse(self.circle.invite_url)
        self.circle.action_open_link()
        first = self.circle.invite_url
        self.assertIn('/my/food/join/', first)
        self.circle.action_close_link()
        self.assertFalse(self.circle.invite_url)
        self.circle.action_open_link()
        self.assertNotEqual(self.circle.invite_url, first)
