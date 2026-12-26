import re

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import HttpCase, new_test_user, tagged

PASSWORD = 'food-talk-test-pw'


@tagged('post_install', '-at_install')
class TestCircleDiscussion(HttpCase):

    def setUp(self):
        super().setUp()
        self.host = new_test_user(
            self.env, login='talk.host', password=PASSWORD, groups='base.group_portal')
        self.anna = new_test_user(
            self.env, login='talk.anna', password=PASSWORD, groups='base.group_portal')
        self.bo = new_test_user(
            self.env, login='talk.bo', password=PASSWORD, groups='base.group_portal')
        self.no_account = self.env['res.partner'].create({'name': 'Utan Konto'})
        self.circle = self.env['clio.food.circle'].create({
            'name': 'Jul', 'host_ids': [Command.set(self.host.partner_id.ids)]})
        self.memberships = self.env['clio.food.membership'].create([
            {'circle_id': self.circle.id, 'partner_id': partner.id, 'is_pending': pending}
            for partner, pending in ((self.anna.partner_id, False), (self.bo.partner_id, True),
                                     (self.no_account, False))])
        self.url = f'/my/food/circle/{self.circle.id}/discussion'

    def _partners(self):
        self.env.invalidate_all()
        return self.circle.discussion_channel_id.channel_member_ids.partner_id

    def _open(self, login):
        self.authenticate(login, PASSWORD)
        page = self.url_open('/my/food')
        token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
        return self.url_open(self.url, data={'csrf_token': token})

    def test_portal_member_can_open_and_write(self):
        response = self._open('talk.anna')
        channel = self.circle.discussion_channel_id
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.url.endswith(f'/discuss/channel/{channel.id}'), response.url)
        self.assertEqual(channel.channel_type, 'group')
        self.make_jsonrpc_request('/mail/message/post', {
            'thread_model': 'discuss.channel', 'thread_id': channel.id,
            'post_data': {'body': 'Vem tar sillen?', 'message_type': 'comment',
                          'subtype_xmlid': 'mail.mt_comment'}})
        self.env.invalidate_all()
        self.assertIn('Vem tar sillen?', ''.join(channel.message_ids.mapped('body')))
        self.assertEqual(self._partners(), self.host.partner_id | self.anna.partner_id)

    def test_pending_and_outsider_get_nothing(self):
        self.assertEqual(self._open('talk.bo').status_code, 404)
        self.assertFalse(self.circle.discussion_channel_id)
        channel = self.circle._ensure_discussion()
        self.authenticate('talk.bo', PASSWORD)
        self.assertEqual(self.url_open(f'/discuss/channel/{channel.id}').status_code, 404)

    def test_membership_changes_follow(self):
        self.circle._ensure_discussion()
        self.memberships[1].is_pending = False
        self.assertIn(self.bo.partner_id, self._partners())
        self.memberships[0].unlink()
        self.assertNotIn(self.anna.partner_id, self._partners())
        self.authenticate('talk.anna', PASSWORD)
        url = f'/discuss/channel/{self.circle.discussion_channel_id.id}'
        self.assertEqual(self.url_open(url).status_code, 404)

    def test_nobody_else_can_be_added(self):
        channel = self.circle._ensure_discussion()
        outsider = new_test_user(self.env, login='talk.out', groups='base.group_user')
        guest = self.env['mail.guest'].create({'name': 'Gäst'})
        for values in ({'partner_id': outsider.partner_id.id}, {'guest_id': guest.id},
                       {'partner_id': self.no_account.id}):
            with self.assertRaises(ValidationError):
                self.env['discuss.channel.member'].create(dict(values, channel_id=channel.id))
        with self.assertRaises(UserError):
            self.circle.with_user(outsider).action_open_discussion()

    def test_deleted_circle_closes_the_channel(self):
        channel = self.circle._ensure_discussion()
        self.circle.unlink()
        self.assertFalse(channel.active)
        self.assertFalse(channel.channel_member_ids)
