# -*- coding: utf-8 -*-
import logging

import psycopg2

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

LOGIN_MAX_LENGTH = 254  # längsta giltiga e-postadress
BATCH_SIZE = 50


class ClioResetRequest(models.Model):
    """Kö för lösenordsåterställningar.

    Webbförfrågan lägger bara en rad här, oavsett om kontot finns. Uppslag och
    mailutskick sker i cron, så att svarstiden inte avslöjar något.
    """

    _name = 'clio.reset.request'
    _description = 'Köad lösenordsåterställning'
    _order = 'id'

    login = fields.Char(required=True)
    website_ref = fields.Integer(help='Webbplatsen begäran kom från')

    @api.model
    def _enqueue(self, login, website_id=False):
        self.create({'login': login[:LOGIN_MAX_LENGTH], 'website_ref': website_id or 0})
        self.env.ref('clio_reset_privacy.ir_cron_process_reset_requests')._trigger()

    @api.model
    def _cron_process(self, batch_size=BATCH_SIZE):
        requests = self.search([], limit=batch_size)
        remaining = self.search_count([])
        for item in requests:
            item._process_one()
            item.unlink()
            remaining -= 1
            if not self.env['ir.cron']._commit_progress(1, remaining=remaining):
                break

    def _process_one(self):
        users = self.env['res.users'].sudo().with_context(website_id=self.website_ref or False)
        try:
            with self.env.cr.savepoint():
                users.reset_password(self.login)
        except psycopg2.OperationalError:
            raise  # samtidighetsfel: låt cron försöka igen
        except Exception:
            _logger.warning(
                'clio_reset_privacy: återställning misslyckades för <%s>',
                self.login, exc_info=True,
            )
