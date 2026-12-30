"""Netflix-import för en person. Går att köra om: inget dubbleras.

Metoderna börjar med ``_`` och nås därför inte via RPC. Anroparen ansvarar för
att kontrollera att den inloggade får importera åt personen.
"""
import logging

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..lib import matching, netflix
from .reco_import import NOLOG

_logger = logging.getLogger(__name__)

SOURCE = 'netflix'
MAX_BYTES = 10 * 1024 * 1024
KINDS = ('film', 'series')

STATS = ('titles', 'new_readings', 'updated', 'unchanged', 'new_works', 'ratings',
         'kept_ratings', 'blocked')


class RecoNetflix(models.AbstractModel):
    _name = 'clio.reco.netflix'
    _description = 'Netflix-import'

    @api.model
    def _import_file(self, user, content, ratings=None, profile=None, dry_run=True):
        """Importera (eller förhandsvisa) en profils historik. Returnerar antal per utfall.

        ``ratings`` är Ratings.csv, som gäller hela kontot: bara ``profile`` läses.
        """
        if len(content) > MAX_BYTES or len(ratings or b'') > MAX_BYTES:
            raise UserError('Filen är för stor för att vara en Netflix-export.')
        profile = (profile or '').strip()
        if ratings and not profile:
            raise UserError('Ange vilken Netflix-profil som betygen ska tas från.')
        self = self.sudo()
        try:
            found = netflix.titles(netflix.parse_history(content), fields.Date.context_today(self))
            rated = netflix.parse_ratings(ratings, profile) if ratings else {}
        except netflix.NetflixError as error:
            raise UserError(str(error)) from error

        def run():
            stats = self._import_titles(user, found, rated)
            if not dry_run:
                self.env.ref('clio_reco.ir_cron_reco_tmdb')._trigger()
            if ratings and not dry_run:
                self._remember_profile(user, profile)
            return stats

        stats = self.env['clio.reco.import']._run_preview(run, dry_run)
        _logger.info('clio_reco: Netflix-import (dry_run=%s) %s', dry_run, stats)
        return stats

    @api.model
    def _import_catalog(self, content, dry_run=True):
        """Lägg bara in filmerna och serierna: ingen tittning, inget betyg, ingen profil.

        Inget som sparas säger vems historik filen var.
        """
        if len(content) > MAX_BYTES:
            raise UserError('Filen är för stor för att vara en Netflix-export.')
        self = self.sudo()
        try:
            found = netflix.titles(netflix.parse_history(content), fields.Date.context_today(self))
        except netflix.NetflixError as error:
            raise UserError(str(error)) from error

        def run():
            index = self._index()
            allowed, blocked = self._without_blocked(found)
            stats = {'titles': len(found), 'new_works': 0, 'blocked': blocked}
            # Sorterat: verkens ordning ska inte spegla i vilken ordning något setts.
            for item in sorted(allowed, key=lambda entry: entry['title']):
                self._work(index, item['title'], item['kind'], stats)
            if not dry_run:
                self.env.ref('clio_reco.ir_cron_reco_tmdb')._trigger()
            return stats

        stats = self.env['clio.reco.import']._run_preview(run, dry_run)
        _logger.info('clio_reco: Netflix-katalogimport (dry_run=%s) %s', dry_run, stats)
        return stats

    # ------------------------------------------------------------ profil

    @api.model
    def _remember_profile(self, user, profile):
        maps = self.env['clio.reco.person.map'].with_context(**NOLOG)
        own = maps.search([('user_id', '=', user.id)])
        if own:
            own.netflix_profile = profile
        else:
            maps.create({'user_id': user.id, 'label': user.login, 'netflix_profile': profile})

    # ------------------------------------------------------------ verk

    @api.model
    def _index(self):
        """{kind: {titelnyckel: verk-id}}. Utan upphovsperson krävs exakt titel."""
        index = {}
        for kind in KINDS:
            work_type = self.env['clio.reco.import']._work_type(kind)
            works = self.env['clio.media.work'].search_read(
                [('work_type_id', '=', work_type.id)], ['name'], order='id desc')
            index[kind] = {matching.title_keys(w['name'])[0]: w['id'] for w in works}
        return index

    @api.model
    def _work(self, index, title, kind, stats):
        key = matching.title_keys(title)[0]
        if key in index[kind]:
            return self.env['clio.media.work'].browse(index[kind][key])
        importer = self.env['clio.reco.import']
        work = importer._create_work({'title': title}, importer._work_type(kind))
        index[kind][key] = work.id
        stats['new_works'] += 1
        return work

    @api.model
    def _without_blocked(self, found):
        """(tillåtna, antal spärrade)."""
        importer = self.env['clio.reco.import']
        keys = {kind: self.env['clio.reco.blocked']._keys(importer._work_type(kind)) for kind in KINDS}
        kept = [item for item in found
                if matching.title_keys(item['title'])[0] not in keys[item['kind']]]
        return kept, len(found) - len(kept)

    @api.model
    def _import_titles(self, user, found, rated):
        index = self._index()
        stats = dict.fromkeys(STATS, 0)
        stats['titles'] = len(found)
        allowed, stats['blocked'] = self._without_blocked(found)
        # Betyg på en spärrad titel ska inte heller skapa den på nytt.
        gone = {item['title'] for item in found} - {item['title'] for item in allowed}
        found, pending = allowed, {t: r for t, r in rated.items() if t not in gone}
        for item in found:
            rating = pending.pop(item['title'], None)
            work = self._work(index, item['title'], item['kind'], stats)
            stats[self._write_reading(user, work, item)] += 1
            if rating:
                self._rate(user, work, rating, stats)
        # Betyg på titlar som inte finns i historiken: betyg men ingen tittning.
        for title, rating in pending.items():
            kind = 'series' if matching.title_keys(title)[0] in index['series'] else 'film'
            self._rate(user, self._work(index, title, kind, stats), rating, stats)
        return stats

    @api.model
    def _rate(self, user, work, rating, stats):
        written = self.env['clio.reco.import']._write_rating(
            user, work, {'rating': rating['rating'], 'source': SOURCE,
                         'date_read': rating['date']})
        stats['ratings' if written else 'kept_ratings'] += 1

    # ------------------------------------------------------------ tittning

    @api.model
    def _write_reading(self, user, work, item):
        """Skapa eller uppdatera. Returnerar 'new_readings', 'updated' eller 'unchanged'."""
        model = self.env['clio.reco.reading'].with_context(**NOLOG)
        readings = model.search([('user_id', '=', user.id), ('work_id', '=', work.id)],
                                order='date_read desc, id desc')
        own = readings.filtered(lambda r: r.source == SOURCE)[:1]
        entry = self._entry(item)
        if not own:
            return self.env['clio.reco.import']._write_entry(user, work, entry)['outcome']
        changes = self._own_changes(own, readings, item)
        if not changes:
            return 'unchanged'
        own.write(changes)
        return 'updated'

    @api.model
    def _own_changes(self, reading, readings, item):
        """En äldre Netflix-läsning följer med när man sett mer."""
        # Sett blir aldrig osett, och ett svar "inte sett" står kvar.
        status = reading.status if reading.status in ('read', 'not_seen') else item['status']
        vals = {'status': status}
        if item['episode_count']:
            vals['episode_count'] = max(reading.episode_count, item['episode_count'])
        # En series datum flyttas till senaste avsnittet, en films datum står kvar.
        date_read = item['date_read']
        if (date_read and (not reading.date_read or item['kind'] == 'series')
                and date_read not in (readings - reading).mapped('date_read')
                and (not reading.date_read or date_read > reading.date_read)):
            vals['date_read'] = date_read
        return {name: value for name, value in vals.items() if reading[name] != value}

    @api.model
    def _entry(self, item):
        entry = {
            'title': item['title'], 'source': SOURCE, 'format': 'video',
            'status': item['status'], 'date_read': item['date_read'] or False,
            'date_added': item['date_added'] or False,
        }
        if item['episode_count']:
            entry['episode_count'] = item['episode_count']
        return entry
