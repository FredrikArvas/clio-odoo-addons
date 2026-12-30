"""Bokomslag från Open Library, hämtade på ISBN i bakgrunden och sparade här.

Avstängt tills systemparametern clio_reco.openlibrary_daily anger hur många
böcker som får slås upp per dygn. En bild som redan finns skrivs aldrig över.

Hämtningen går bara dagtid och är avsiktligt långsam och oregelbunden: jobbet väcks ofta, men hoppar
över ungefär varannan gång och tar annars några få böcker med olika långa pauser.
"""
import base64
import logging
import random
import time
import urllib.error
from datetime import timedelta
from zoneinfo import ZoneInfo

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..lib import openlibrary

_logger = logging.getLogger(__name__)

DAILY_PARAMETER = 'clio_reco.openlibrary_daily'
RUN_CHANCE = 0.5                    # andel av körningarna som gör något
BOOKS_PER_RUN = (4, 15)
DAYTIME = range(8, 20)              # timmar, svensk tid
TIMEZONE = ZoneInfo('Europe/Stockholm')
PAUSE = (4, 12)                     # sekunder mellan anrop, slumpas varje gång
MAX_SECONDS = 60                    # Odoo avbryter bakgrundsjobb efter 120 sekunder
RETRY_AFTER = timedelta(days=180)   # omslag tillkommer, men sällan
DAY = timedelta(hours=20)           # kortare än ett dygn så att körningen inte glider
REFUSED = (403, 429)


class ClioMediaWorkCover(models.Model):
    _inherit = 'clio.media.work'

    cover_state = fields.Selection(
        [('found', 'Hittat'), ('missing', 'Saknas')], string='Omslag', copy=False, index=True)
    cover_checked_at = fields.Datetime(string='Omslag kontrollerat', copy=False, index=True)
    cover_isbn = fields.Char(
        string='Omslag från ISBN', copy=False,
        help='Utgåvan som bilden kommer från. Tomt när bilden är inlagd för hand.')
    cover_url = fields.Char(string='Omslagets källa', compute='_compute_cover_url')

    @api.depends('cover_isbn')
    def _compute_cover_url(self):
        for work in self:
            work.cover_url = (f'https://openlibrary.org/isbn/{work.cover_isbn}'
                              if work.cover_isbn else False)

    def write(self, vals):
        # En bild som byts eller tas bort för hand kommer inte längre från Open Library.
        if 'image_1920' in vals and 'cover_isbn' not in vals:
            vals = dict(vals, cover_isbn=False)
        return super().write(vals)

    @api.model
    def _cover_budget(self):
        """Hur många böcker som får slås upp nu."""
        value = self.env['ir.config_parameter'].sudo().get_param(DAILY_PARAMETER) or '0'
        try:
            daily = int(value)
        except ValueError:
            _logger.warning('clio_reco: %s är inte ett heltal.', DAILY_PARAMETER)
            return 0
        used = self.search_count([('cover_checked_at', '>', fields.Datetime.now() - DAY)])
        return max(0, daily - used)

    @api.model
    def _cover_pending(self, limit=None):
        stale = fields.Datetime.now() - RETRY_AFTER
        return self.search([
            ('work_type_id.code', '=', 'book'),
            ('identifier_ids.scheme', '=', 'isbn'),
            ('image_1920', '=', False),
            '|', ('cover_state', '=', False),
            '&', ('cover_state', '=', 'missing'), ('cover_checked_at', '<', stale),
        ], order='id', limit=limit)

    @api.model
    def _cover_is_daytime(self, now=None):
        now = now or fields.Datetime.now()
        return now.replace(tzinfo=ZoneInfo('UTC')).astimezone(TIMEZONE).hour in DAYTIME

    @api.model
    def _cron_covers(self):
        budget = self._cover_budget() if self._cover_is_daytime() else 0
        if not budget or random.random() >= RUN_CHANCE:
            return
        works = self._cover_pending(limit=min(budget, random.randint(*BOOKS_PER_RUN)))
        if works:
            works._cover_fetch()

    def _cover_fetch(self):
        """Slå upp böckernas ISBN i ett anrop och hämta de omslag som finns.

        Allt hämtas innan något skrivs, så att inga rader är låsta under pauserna.
        Böcker som inte hinns med eller avbryts står kvar i kön.
        """
        started = time.monotonic()
        fetched = []
        try:
            isbns = {work.id: work._cover_isbns() for work in self}
            wanted = [isbn for numbers in isbns.values() for isbn in numbers]
            found = openlibrary.find_covers(wanted) if wanted else {}
            for work in self:
                isbn = next((i for i in isbns[work.id] if i in found), None)
                if isbn and time.monotonic() - started > MAX_SECONDS:
                    break
                fetched.append((work, isbn, work._cover_download(found[isbn]) if isbn else None))
        except (OSError, ValueError) as error:
            _logger.warning('clio_reco: omslagshämtningen avbröts: %s', error)
        for work, isbn, content in fetched:
            work._cover_store(isbn, content)

    def _cover_download(self, cover_id):
        self.ensure_one()
        time.sleep(random.uniform(*PAUSE))
        try:
            return openlibrary.cover(cover_id)
        except urllib.error.HTTPError as error:
            if error.code in REFUSED:
                raise
            # Ett trasigt omslag får inte stoppa kön.
            _logger.warning('clio_reco: omslag för verk %s: %s', self.id, error)
            return None

    def _cover_isbns(self):
        self.ensure_one()
        values = self.identifier_ids.filtered(lambda i: i.scheme == 'isbn').mapped('value')
        return list(dict.fromkeys(i for i in map(openlibrary.clean_isbn, values) if i))

    def _cover_store(self, isbn, content):
        self.ensure_one()
        checked = {'cover_checked_at': fields.Datetime.now()}
        if content:
            try:
                with self.env.cr.savepoint():
                    self.write(dict(checked, cover_state='found', cover_isbn=isbn,
                                    image_1920=base64.b64encode(content)))
                return
            except (UserError, ValueError) as error:
                _logger.warning('clio_reco: omslag för verk %s gick inte att läsa: %s', self.id, error)
        self.write(dict(checked, cover_state='missing'))
