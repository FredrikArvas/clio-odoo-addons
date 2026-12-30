"""Engelsk titel, beskrivning, upphov och affisch på filmer och serier, hämtade från TMDB i bakgrunden."""
import base64
import logging
import os
import time
from datetime import timedelta

from markupsafe import Markup

from odoo import api, fields, models
from odoo.tools import is_html_empty

from ..lib import tmdb

_logger = logging.getLogger(__name__)

DEFAULT_KEY_ENV = 'TMDB_API_KEY'
REFRESH_AFTER = timedelta(days=150)  # TMDB: hämta om inom sex månader
BATCH_SIZE = 20
PAUSE = 0.3
MAX_ERRORS = 5


class ClioMediaWorkTmdb(models.Model):
    _inherit = 'clio.media.work'

    title_en = fields.Char(string='Engelsk titel', index=True)
    tmdb_id = fields.Integer(
        string='TMDB-id', copy=False,
        help='Fylls i automatiskt. Ange för hand när träffen saknas eller är fel.')
    tmdb_state = fields.Selection(
        [('found', 'Hittad'), ('missing', 'Saknas')], string='TMDB', copy=False, index=True)
    tmdb_votes = fields.Integer(string='Röster på TMDB', copy=False, index=True)
    tmdb_url = fields.Char(string='TMDB-sida', compute='_compute_tmdb_url')
    tmdb_checked_at = fields.Datetime(string='Hämtad från TMDB', copy=False)

    @api.depends('tmdb_id', 'work_type_id')
    def _compute_tmdb_url(self):
        for work in self:
            path = tmdb.PATHS.get(work.work_type_id.code)
            work.tmdb_url = (f'https://www.themoviedb.org/{path}/{work.tmdb_id}'
                             if path and work.tmdb_id else False)

    def write(self, vals):
        # Ett id angivet för hand hämtas vid nästa körning.
        if 'tmdb_id' in vals and 'tmdb_state' not in vals:
            vals = dict(vals, tmdb_state=False)
            self.env.ref('clio_reco.ir_cron_reco_tmdb').sudo()._trigger()
        return super().write(vals)

    @api.model
    def _tmdb_key(self):
        name = self.env['ir.config_parameter'].sudo().get_param(
            'clio_reco.tmdb_api_key_env') or DEFAULT_KEY_ENV
        return os.environ.get(name, '').strip()

    @api.model
    def _tmdb_pending(self):
        stale = fields.Datetime.now() - REFRESH_AFTER
        return self.search([
            ('work_type_id.code', 'in', list(tmdb.PATHS)),
            '|', ('tmdb_state', '=', False), ('tmdb_checked_at', '<', stale),
        ], order='id')

    @api.model
    def _cron_tmdb(self):
        key = self._tmdb_key()
        if not key:
            _logger.info('clio_reco: ingen TMDB-nyckel, hoppar över.')
            return
        works = self._tmdb_pending()
        remaining, errors, done = len(works), 0, 0
        for work in works:
            try:
                work._tmdb_fetch(key)
            except (OSError, ValueError) as error:
                _logger.warning('clio_reco: TMDB-uppslag misslyckades för verk %s: %s',
                                work.id, type(error).__name__)
                errors += 1
                if errors >= MAX_ERRORS:
                    break
                continue
            errors, done, remaining = 0, done + 1, remaining - 1
            if done % BATCH_SIZE == 0:
                if not self.env['ir.cron']._commit_progress(BATCH_SIZE, remaining=remaining):
                    return
            time.sleep(PAUSE)
        self.env['ir.cron']._commit_progress(done % BATCH_SIZE, remaining=remaining if not errors else 0)

    def _tmdb_fetch(self, key):
        self.ensure_one()
        info = tmdb.lookup(self.name, self.work_type_id.code, key, tmdb_id=self.tmdb_id or None)
        if info and info['is_blocked']:
            _logger.info('clio_reco: verk %s raderas och spärras (nyckelord hos TMDB).', self.id)
            self._reco_block('Nyckelord hos TMDB')
            return
        vals = {'tmdb_state': 'found' if info else 'missing', 'tmdb_checked_at': fields.Datetime.now()}
        if info:
            vals.update(tmdb_id=info['tmdb_id'], title_en=info['title_en'] or False)
            vals['tmdb_votes'] = info['votes']
            # Upphov, genrer och beskrivning som redan finns skrivs aldrig över.
            if info['genres'] and not self.genre_ids:
                importer = self.env['clio.reco.import']
                vals['genre_ids'] = [(6, 0, [importer._genre(n).id for n in info['genres']])]
            if info['creators'] and not self.author:
                vals['author'] = info['creators']
            if info['overview'] and is_html_empty(self.description):
                vals['description'] = Markup('<p>%s</p>') % info['overview']
            if info['poster_path']:
                vals['image_1920'] = base64.b64encode(tmdb.poster(info['poster_path']))
        self.write(vals)
