"""Sparade ISBN-uppslag. Ett nummer slås upp en gång, i bakgrunden.

Tabellen säger inget om vem som läst något.
"""
import logging
import time

from odoo import api, fields, models

from ..lib import libris

_logger = logging.getLogger(__name__)

BATCH_SIZE = 50
PAUSE = 0.3        # sekunder mellan anrop till Libris
MAX_ERRORS = 5     # fel i rad innan körningen ger upp till nästa gång


class RecoIsbn(models.Model):
    _name = 'clio.reco.isbn'
    _description = 'ISBN-uppslag'
    _rec_name = 'isbn'

    isbn = fields.Char(required=True, index=True, string='ISBN')
    state = fields.Selection(
        [('pending', 'Väntar'), ('found', 'Hittad'), ('missing', 'Saknas')],
        default='pending', required=True, index=True, string='Läge')
    title = fields.Char(string='Titel')
    author = fields.Char(string='Författare')
    year = fields.Integer(string='År')
    checked_at = fields.Datetime(string='Kontrollerad')

    _unique_isbn = models.Constraint('UNIQUE(isbn)', 'ISBN finns redan.')

    @api.model
    def _request(self, isbns):
        """Ställ okända ISBN i kö och väck cronjobbet. Returnerar antalet väntande."""
        wanted = [i for i in dict.fromkeys(isbns) if i]
        known = self.search([('isbn', 'in', wanted)])
        missing = [i for i in wanted if i not in set(known.mapped('isbn'))]
        created = self.create([{'isbn': isbn} for isbn in missing])
        pending = len(created) + len(known.filtered(lambda r: r.state == 'pending'))
        if pending:
            self.env.ref('clio_reco.ir_cron_reco_isbn')._trigger()
        return pending

    @api.model
    def _results(self, isbns):
        """{isbn: {'author', 'year'}} för de ISBN som har en författare."""
        rows = self.search([('isbn', 'in', list(isbns)), ('state', '=', 'found')])
        return {r.isbn: {'author': r.author, 'year': r.year} for r in rows}

    @api.model
    def _cron_lookup(self):
        records = self.search([('state', '=', 'pending')], order='id')
        remaining = len(records)
        errors = done = 0
        for record in records:
            try:
                info = libris.lookup(record.isbn)
            except (OSError, ValueError) as error:
                _logger.warning('clio_reco: ISBN-uppslag misslyckades: %s', error)
                errors += 1
                if errors >= MAX_ERRORS:
                    break
                continue
            errors = 0
            record.write(dict(info or {}, state='found' if info else 'missing',
                              checked_at=fields.Datetime.now()))
            done += 1
            remaining -= 1
            if done % BATCH_SIZE == 0:
                # Slut på körtid → Odoo kör jobbet igen så länge något återstår.
                if not self.env['ir.cron']._commit_progress(BATCH_SIZE, remaining=remaining):
                    return
            time.sleep(PAUSE)
        self.env['ir.cron']._commit_progress(done % BATCH_SIZE, remaining=remaining if not errors else 0)
