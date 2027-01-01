import logging
import os
import subprocess

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import config

from .clio_cockpit import _call

_logger = logging.getLogger(__name__)


def _pretty_size(size_bytes):
    if size_bytes >= 1024 ** 3:
        return f"{size_bytes / 1024 ** 3:.1f} GB"
    if size_bytes >= 1024 ** 2:
        return f"{size_bytes / 1024 ** 2:.0f} MB"
    if size_bytes >= 1024:
        return f"{size_bytes / 1024:.0f} KB"
    return f"{size_bytes} B"


class ClioDbSize(models.Model):
    _name        = 'clio.db.size'
    _description = 'Clio — Databasstorlekar'
    _order       = 'environment, total_size_bytes desc'
    _rec_name    = 'db_name'

    db_name               = fields.Char(string='Databas', required=True, index=True)
    environment           = fields.Selection(
        [('prod', 'Produktion'), ('test', 'Test')],
        string='Miljö', required=True, default='prod', index=True)
    pg_size_bytes         = fields.Integer(string='PostgreSQL (bytes)', default=0)
    pg_size_pretty        = fields.Char(string='PostgreSQL', default='—')
    filestore_size_bytes  = fields.Integer(string='Filestore (bytes)', default=0)
    filestore_size_pretty = fields.Char(string='Filestore', default='—')
    total_size_bytes      = fields.Integer(string='Totalt (bytes)', default=0)
    total_size_pretty     = fields.Char(string='Totalt', default='—')
    last_synced           = fields.Datetime(string='Senast synkad', copy=False)

    @api.model
    def action_sync_db_sizes(self):
        self._store_sizes('prod', self._prod_sizes())
        try:
            test_sizes = self._test_sizes()
        except UserError as exc:
            # Testraderna får stå kvar; "Senast synkad" visar hur gamla de är.
            _logger.warning('Testmiljöns databaser kunde inte hämtas: %s', exc)
            self.env.user._bus_send('simple_notification', {
                'type':    'warning',
                'title':   'Testmiljön kunde inte läsas',
                'message': str(exc),
            })
        else:
            self._store_sizes('test', test_sizes)
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def _prod_sizes(self):
        """{databas: (postgres-bytes, filestore-bytes)} i den egna servern."""
        self.env.cr.execute("""
            SELECT datname, pg_database_size(datname)::bigint
            FROM pg_catalog.pg_database
            WHERE datistemplate = false
              AND datname NOT IN ('postgres')
        """)
        return {
            db_name: (pg_bytes, self._filestore_bytes(db_name))
            for db_name, pg_bytes in self.env.cr.fetchall()
        }

    def _filestore_bytes(self, db_name):
        db_path = config.filestore(db_name)
        if not os.path.isdir(db_path):
            return 0
        try:
            result = subprocess.run(
                ['du', '-sb', db_path],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode == 0:
                return int(result.stdout.split()[0])
        except Exception as exc:
            _logger.warning('Filestore du failed for %s: %s', db_name, exc)
        return 0

    def _test_sizes(self):
        """Som _prod_sizes, för testmiljön. Den nås bara via clio-service på värden."""
        result = _call(self.env, '/testdb/sizes')
        return {
            row['name']: (int(row['pg_bytes']), int(row['filestore_bytes']))
            for row in result['databases']
        }

    def _store_sizes(self, environment, sizes):
        now = fields.Datetime.now()
        for db_name, (pg_bytes, fs_bytes) in sizes.items():
            total = pg_bytes + fs_bytes
            vals = {
                'pg_size_bytes':         pg_bytes,
                'pg_size_pretty':        _pretty_size(pg_bytes),
                'filestore_size_bytes':  fs_bytes,
                'filestore_size_pretty': _pretty_size(fs_bytes) if fs_bytes else '—',
                'total_size_bytes':      total,
                'total_size_pretty':     _pretty_size(total),
                'last_synced':           now,
            }
            existing = self.search(
                [('environment', '=', environment), ('db_name', '=', db_name)], limit=1)
            if existing:
                existing.write(vals)
            else:
                self.create(dict(vals, db_name=db_name, environment=environment))

        self.search([
            ('environment', '=', environment),
            ('db_name', 'not in', list(sizes)),
        ]).unlink()

    @api.model
    def action_sync_and_open(self):
        self.action_sync_db_sizes()
        return {
            'type':      'ir.actions.act_window',
            'name':      'Databasstorlekar',
            'res_model': 'clio.db.size',
            'view_mode': 'list',
            'view_id':   self.env.ref('clio_cockpit.view_clio_db_size_list').id,
        }
