import re
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, new_test_user, tagged

PASSWORD = 'food-circle-test-pw'
USER = 'base.group_user,clio_food.group_clio_food_user'


@tagged('post_install', '-at_install')
class TestCircle(HttpCase):
    """vard leder sällskapet, med och tyst är medlemmar, ute står utanför."""

    def setUp(self):
        super().setUp()

        def user(login, name, groups='base.group_portal'):
            return new_test_user(self.env, login=login, name=name, password=PASSWORD,
                                 groups=groups)

        self.vard = user('circle.vard', 'Vera Värd', USER)
        self.med = user('circle.med', 'Mats Medlem', USER)
        self.tyst = user('circle.tyst', 'Tyra Tyst')
        self.ute = user('circle.ute', 'Ulf Utanför', USER)
        self.nuts = self.env.ref('clio_food.item_nuts')
        self.circle = self.env['clio.food.circle'].create({
            'name': 'Jul på landet', 'host_ids': [Command.set(self.vard.partner_id.ids)],
            'membership_ids': [
                Command.create({'partner_id': self.med.partner_id.id}),
                Command.create({'partner_id': self.tyst.partner_id.id}),
            ]})
        (self.med | self.tyst).partner_id.food_consent_date = '2026-12-28 12:00:00'
        for person in (self.med, self.tyst):
            self.env['clio.food.preference'].create(
                {'partner_id': person.partner_id.id, 'item_id': self.nuts.id, 'level': 'allergy'})
            person.partner_id.action_food_confirm()

    def _membership(self, user):
        return self.circle.membership_ids.filtered(lambda m: m.partner_id == user.partner_id)

    def _share(self, user):
        self._membership(user).with_user(user).sudo().write({'is_shared': True})

    def _sees(self, viewer, person):
        self.env.invalidate_all()
        return bool(self.env['clio.food.preference'].with_user(viewer).search(
            [('partner_id', '=', person.partner_id.id)]))

    def test_nothing_is_shared_by_default(self):
        self.assertEqual(self.circle.visibility, 'hosts')
        self.assertFalse(self._sees(self.vard, self.med))

    def test_hosts_see_shared_members_only(self):
        self._share(self.med)
        self.assertTrue(self._sees(self.vard, self.med))
        self.assertFalse(self._sees(self.vard, self.tyst))
        self.assertFalse(self._sees(self.ute, self.med))

    def test_members_visibility(self):
        self.circle.membership_ids = [Command.create({'partner_id': self.ute.partner_id.id})]
        self._share(self.med)
        self.assertFalse(self._sees(self.ute, self.med))
        self.circle.visibility = 'members'
        self._share(self.med)
        self.assertTrue(self._sees(self.ute, self.med))

    def test_widening_resets_sharing(self):
        self._share(self.med)
        self.circle.visibility = 'members'
        self.assertFalse(self._membership(self.med).is_shared)
        self._share(self.med)
        self.circle.host_ids = [Command.link(self.ute.partner_id.id)]
        self.assertFalse(self._membership(self.med).is_shared)

    def test_narrowing_keeps_sharing(self):
        self.circle.visibility = 'members'
        self._share(self.med)
        self.circle.visibility = 'hosts'
        self.assertTrue(self._membership(self.med).is_shared)

    def test_ended_circle_shows_nothing(self):
        self._share(self.med)
        self.circle.end_date = fields.Date.today() - timedelta(days=1)
        self.assertFalse(self._sees(self.vard, self.med))

    def test_only_the_person_can_turn_on_sharing(self):
        with self.assertRaises(AccessError):
            self._membership(self.med).with_user(self.vard).write({'is_shared': True})
        with self.assertRaises(AccessError):
            self.env['clio.food.circle'].with_user(self.ute).create({
                'name': 'Fälla', 'membership_ids': [Command.create(
                    {'partner_id': self.med.partner_id.id, 'is_shared': True})]})
        self._membership(self.med).with_user(self.med).write({'is_shared': True})
        self.assertTrue(self._membership(self.med).shared_date)

    def test_outsider_cannot_see_or_join(self):
        circle = self.circle.with_user(self.ute)
        with self.assertRaises(AccessError):
            circle.read(['name'])
        with self.assertRaises(AccessError):
            circle.write({'host_ids': [Command.link(self.ute.partner_id.id)]})

    def test_guestlist_treats_unshared_as_unknown(self):
        self._share(self.med)
        wizard = self.env['clio.food.guestlist'].with_user(self.vard).create({
            'circle_id': self.circle.id,
            'partner_ids': [Command.set((self.med | self.tyst).partner_id.ids)]})
        wizard.action_run()
        self.assertEqual(wizard.unknown_ids, self.tyst.partner_id)
        self.assertEqual(wizard.excluded_ids.guests, 'Mats Medlem (allergi)')

    def test_summary_colours_levels_and_groups_likes(self):
        milk = self.env.ref('clio_food.item_milk')
        cheese = self.env['clio.food.item'].create({'name': 'Testost', 'parent_id': milk.id})
        self.env['clio.food.preference'].create(
            {'partner_id': self.med.partner_id.id, 'item_id': cheese.id, 'level': 'like'})
        self._share(self.med)
        page = self._get(self.vard, f'/my/food/circle/{self.circle.id}').text
        self.assertIn('o_food_level_allergy', page)
        likes = page[page.index('o_food_likes'):]
        self.assertLess(likes.index(milk.name), likes.index('Testost'))

    def test_cannot_confirm_a_list_you_cannot_see(self):
        with self.assertRaises(AccessError):
            self.med.partner_id.with_user(self.vard).action_food_confirm()

    def _get(self, user, url):
        self.authenticate(user.login, PASSWORD)
        return self.url_open(url)

    def test_portal_share_and_host_view(self):
        url = f'/my/food/circle/{self.circle.id}'
        page = self._get(self.tyst, '/my/food')
        self.assertIn('Jul på landet', page.text)
        self.assertEqual(self._get(self.tyst, url).status_code, 404)

        membership = self._membership(self.tyst)
        token = re.search(r'name="csrf_token" value="([^"]+)"',
                          self._get(self.tyst, '/my/food').text).group(1)
        self.url_open('/my/food/circle/share', data={
            'csrf_token': token, 'membership_id': membership.id, 'share': '1'})
        self.env.invalidate_all()
        self.assertTrue(membership.is_shared)

        page = self._get(self.vard, url)
        self.assertEqual(page.status_code, 200)
        self.assertIn('Tyra Tyst (allergi)', page.text)
        self.assertIn('Delar inte: Mats Medlem', page.text)
        self.assertEqual(self._get(self.ute, url).status_code, 404)

    def test_onboarding_is_open_until_the_list_is_used(self):
        new = new_test_user(self.env, login='circle.ny', password=PASSWORD,
                            groups='base.group_portal')
        opened = re.compile(r'<details[^>]*o_food_onboarding[^>]*\bopen=')
        self.assertRegex(self._get(new, '/my/food').text, opened)
        page = self._get(self.med, '/my/food').text
        self.assertIn('Så här fungerar det', page)
        self.assertNotRegex(page, opened)

    def _add(self, **data):
        self.authenticate(self.tyst.login, PASSWORD)
        data['csrf_token'] = re.search(r'name="csrf_token" value="([^"]+)"',
                                       self.url_open('/my/food').text).group(1)
        self.url_open('/my/food/add', data=data)
        self.env.invalidate_all()

    def test_portal_new_item_in_family(self):
        fruit = self.env.ref('clio_food.item_nuts')
        self._add(level='allergy', new_name='  Paranötter ', parent_id=fruit.id)
        item = self.env['clio.food.item']._find_by_name('paranötter')
        self.assertEqual((item.name, item.parent_id, item.allergen, item.is_user_added),
                         ('Paranötter', fruit, 'tree_nuts', True))
        self.assertIn(item, self.tyst.partner_id.food_preference_ids.item_id)

    def test_portal_existing_name_is_reused(self):
        count = self.env['clio.food.item'].search_count([])
        self._add(level='dislike', new_name='KYCKLING')
        self.assertEqual(self.env['clio.food.item'].search_count([]), count)
        self.assertIn(self.env.ref('clio_food.item_poultry'),
                      self.tyst.partner_id.food_preference_ids.item_id)

    def test_portal_new_item_needs_a_level(self):
        count = self.env['clio.food.item'].search_count([])
        self._add(level='', new_name='Kiwi')
        self.assertEqual(self.env['clio.food.item'].search_count([]), count)

    def _post_as(self, user, url, **data):
        self.authenticate(user.login, PASSWORD)
        data['csrf_token'] = re.search(r'name="csrf_token" value="([^"]+)"',
                                       self.url_open('/my/food').text).group(1)
        response = self.url_open(url, data=data)
        self.env.invalidate_all()
        return response

    def test_portal_create_join_and_approve(self):
        self._post_as(self.tyst, '/my/food/circle/new', name='Klassfesten',
                      visibility='members', end_date='')
        circle = self.env['clio.food.circle'].search([('name', '=', 'Klassfesten')])
        self.assertEqual(circle.host_ids, self.tyst.partner_id)
        self._get(self.tyst, f'/my/food/circle/{circle.id}/manage')
        self.env.invalidate_all()
        join = f'/my/food/join/{circle.invite_token}'

        self._post_as(self.ute, join)
        row = circle.membership_ids.filtered(lambda m: m.partner_id == self.ute.partner_id)
        self.assertFalse(row.is_pending)
        self.assertFalse(row.is_shared)
        self.assertTrue(circle._can_view_lists(self.ute.partner_id))

        # En väntande rad (äldre förfrågan) godkänns fortfarande av värden.
        row.is_pending = True
        self.assertFalse(circle._can_view_lists(self.ute.partner_id))
        request_row = row

        self._post_as(self.tyst, f'/my/food/circle/{circle.id}/member',
                      membership_id=request_row.id, action='approve')
        self.assertFalse(request_row.is_pending)
        self.assertTrue(circle._can_view_lists(self.ute.partner_id))

    def test_portal_only_host_manages(self):
        base = f'/my/food/circle/{self.circle.id}'
        self.assertEqual(self._get(self.tyst, base + '/manage').status_code, 404)
        for url in ('/update', '/newlink', '/delete', '/member'):
            self.assertEqual(self._post_as(self.tyst, base + url, name='Kapad').status_code, 404)
        self.assertEqual(self.circle.name, 'Jul på landet')

    def test_portal_leave(self):
        self._post_as(self.tyst, '/my/food/circle/leave',
                      membership_id=self._membership(self.tyst).id)
        self.assertNotIn(self.tyst.partner_id, self.circle.membership_ids.partner_id)

    def test_portal_cannot_share_for_someone_else(self):
        self.authenticate(self.tyst.login, PASSWORD)
        token = re.search(r'name="csrf_token" value="([^"]+)"',
                          self.url_open('/my/food').text).group(1)
        response = self.url_open('/my/food/circle/share', data={
            'csrf_token': token, 'membership_id': self._membership(self.med).id, 'share': '1'})
        self.assertEqual(response.status_code, 404)
        self.env.invalidate_all()
        self.assertFalse(self._membership(self.med).is_shared)
