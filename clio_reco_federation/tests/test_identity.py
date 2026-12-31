import uuid

from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install', 'clio_reco_federation')
class TestFederationIdentity(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.anna, cls.bo = [
            new_test_user(cls.env, login=f'{name}@federation.test', groups='base.group_portal')
            for name in ('anna', 'bo')]

    def test_database_uid_is_created_once(self):
        identity = self.env['clio.reco.federation.identity']
        first = identity._database_uid()
        self.assertEqual(str(uuid.UUID(first)), first)
        self.assertEqual(identity._ensure_database_uid(), first)

    def test_person_has_no_id_before_asking(self):
        self.assertFalse(self.anna.reco_federation_uid)

    def test_person_id_is_stable_random_and_not_derived_from_login(self):
        first = self.anna._reco_federation_ensure_uid()
        self.assertEqual(self.anna._reco_federation_ensure_uid(), first)
        self.assertNotEqual(self.bo._reco_federation_ensure_uid(), first)
        self.assertNotIn('anna', first)

    def test_code_gives_the_same_id_on_another_account(self):
        # Kontot i den andra databasen spelas av bo, efter att anna släppt koden.
        uid = self.anna._reco_federation_ensure_uid()
        code = self.anna._reco_federation_code()
        self.anna.sudo().write({'reco_federation_key': False, 'reco_federation_uid': False})
        self.assertEqual(self.bo._reco_federation_link(f' {code.upper()} '), uid)

    def test_code_cannot_be_used_twice_in_one_database(self):
        code = self.anna._reco_federation_code()
        with self.assertRaises(UserError):
            self.bo._reco_federation_link(code)

    def test_invalid_code(self):
        for code in ('', False, 'abc', 'z' * 32):
            with self.assertRaises(UserError):
                self.anna._reco_federation_link(code)

    def test_id_and_code_are_hidden_from_others(self):
        self.anna._reco_federation_ensure_uid()
        for field in ('reco_federation_uid', 'reco_federation_key'):
            with self.assertRaises(AccessError):
                self.anna.with_user(self.bo).read([field])
