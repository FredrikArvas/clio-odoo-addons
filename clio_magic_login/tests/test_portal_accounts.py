from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestPortalAccounts(TransactionCase):

    def setUp(self):
        super().setUp()
        self.users = self.env['res.users']

    def test_creates_only_a_portal_account(self):
        user = self.users._create_portal_user('Ny.Person@Example.com', name='Ny Person')
        self.assertEqual(user.login, 'ny.person@example.com')
        self.assertTrue(user.share)
        self.assertFalse(user.has_group('base.group_user'))

    def test_internal_groups_are_refused(self):
        for group in ('base.group_user', 'base.group_system'):
            with self.assertRaises(UserError):
                self.users._create_portal_user(
                    'x@example.com', groups=self.env.ref(group), name='X')

    def test_taken_or_invalid_address_is_refused(self):
        new_test_user(self.env, login='tagen_1@example.com')
        for email in ('TAGEN_1@example.com', 'inte en adress', ''):
            with self.assertRaises(UserError):
                self.users._create_portal_user(email, name='X')

    def test_underscore_is_not_a_wildcard(self):
        new_test_user(self.env, login='tagenX1@example.com')
        self.assertFalse(self.users._find_by_login('tagen_1@example.com'))
