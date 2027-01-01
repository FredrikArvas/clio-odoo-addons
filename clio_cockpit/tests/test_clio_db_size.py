# Kör: docker exec odoo-odoo-1 odoo --db_host=db --db_user=odoo --db_password=odoo
#       --test-enable --log-level=test --no-http -u clio_cockpit -d aiab --stop-after-init
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase

_CALL = 'odoo.addons.clio_cockpit.models.clio_db_size._call'
_TEST_REPLY = {'ok': True, 'databases': [
    {'name': 'aiab', 'pg_bytes': 2000, 'filestore_bytes': 500},
]}


class TestClioDbSize(TransactionCase):

    def setUp(self):
        super().setUp()
        patcher = patch(_CALL, return_value=_TEST_REPLY)
        self.call = patcher.start()
        self.addCleanup(patcher.stop)

    def test_sync_creates_records(self):
        DbSize = self.env['clio.db.size']
        DbSize.action_sync_db_sizes()
        records = DbSize.search([])
        self.assertTrue(len(records) > 0, 'Inga poster skapades efter sync')
        for rec in records:
            self.assertGreater(rec.pg_size_bytes, 0,
                               f'{rec.db_name}: pg_size_bytes är noll')
            self.assertTrue(rec.pg_size_pretty,
                            f'{rec.db_name}: pg_size_pretty saknas')
            self.assertGreaterEqual(rec.total_size_bytes, rec.pg_size_bytes,
                                    f'{rec.db_name}: total < pg')

    def test_sync_removes_records_for_dropped_databases(self):
        DbSize = self.env['clio.db.size']
        DbSize.create({'db_name': 'finns_inte_längre_xyz'})
        DbSize.action_sync_db_sizes()
        self.assertFalse(DbSize.search([('db_name', '=', 'finns_inte_längre_xyz')]),
                         'Rad för borttagen databas ska rensas vid sync')

    def test_sync_lists_test_databases_beside_prod(self):
        DbSize = self.env['clio.db.size']
        DbSize.action_sync_db_sizes()
        test_rows = DbSize.search([('environment', '=', 'test')])
        self.assertEqual(test_rows.mapped('db_name'), ['aiab'])
        self.assertEqual(test_rows.total_size_bytes, 2500)
        self.assertTrue(DbSize.search_count([('environment', '=', 'prod')]))

    def test_unreachable_test_environment_keeps_old_rows(self):
        DbSize = self.env['clio.db.size']
        DbSize.action_sync_db_sizes()
        self.call.side_effect = UserError('nere')
        with self.assertLogs(
                'odoo.addons.clio_cockpit.models.clio_db_size', level='WARNING'):
            DbSize.action_sync_db_sizes()
        self.assertEqual(
            DbSize.search([('environment', '=', 'test')]).mapped('db_name'), ['aiab'])
        self.assertTrue(DbSize.search_count([('environment', '=', 'prod')]))

    def test_filestore_path_comes_from_odoo_config(self):
        from odoo.tools import config
        self.assertTrue(config.filestore('abc').endswith('/filestore/abc'))

    def test_action_sync_and_open_returns_act_window(self):
        DbSize = self.env['clio.db.size']
        result = DbSize.action_sync_and_open()
        self.assertEqual(result['type'], 'ir.actions.act_window')
        self.assertEqual(result['res_model'], 'clio.db.size')
