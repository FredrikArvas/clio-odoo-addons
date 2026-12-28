"""Storytel-import för en person. Går att köra om: inget dubbleras.

Metoderna börjar med ``_`` och nås därför inte via RPC. Anroparen ansvarar för
att kontrollera att den inloggade får importera åt personen.
"""
import logging
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..lib import matching, storytel
from .reco_import import NOLOG

_logger = logging.getLogger(__name__)

SOURCE = 'storytel'
MAX_BYTES = 2 * 1024 * 1024
SAME_READING = timedelta(days=60)  # närmare än så är det samma läsning som i en annan källa

STATS = ('books', 'new_readings', 'updated', 'unchanged', 'new_works', 'queued',
         'ignored', 'waiting', 'skipped')


class RecoStorytel(models.AbstractModel):
    _name = 'clio.reco.storytel'
    _description = 'Storytel-import'

    @api.model
    def _import_file(self, user, content, dry_run=True):
        """Importera (eller förhandsvisa) en export. Returnerar antal per utfall."""
        if len(content) > MAX_BYTES:
            raise UserError('Filen är för stor för att vara en Storytel-export.')
        try:
            account, rows = storytel.parse(content)
        except storytel.StorytelError as error:
            raise UserError(str(error)) from error
        self = self.sudo()
        self._check_account(user, account)

        lookups = self.env['clio.reco.isbn']
        catalogue = self._catalogue_authors([r['isbn'] for r in rows])
        pending = lookups._request(r['isbn'] for r in rows if r['isbn'] not in catalogue)
        books = storytel.books(rows, {**lookups._results(r['isbn'] for r in rows), **catalogue},
                               fields.Date.context_today(self))

        # Förhandsvisningen är en riktig körning som rullas tillbaka: exakta siffror.
        savepoint = self.env.cr.savepoint()
        try:
            stats = self._import_books(user, books)
            if not dry_run:
                self._remember_account(user, account)
        except Exception:
            savepoint.close(rollback=True)
            raise
        savepoint.close(rollback=dry_run)
        if dry_run:
            self.env.invalidate_all(flush=False)
        stats['pending_isbn'] = pending
        _logger.info('clio_reco: Storytel-import (dry_run=%s) %s', dry_run, stats)
        return stats

    # ------------------------------------------------------------ konto

    @api.model
    def _check_account(self, user, account):
        maps = self.env['clio.reco.person.map']
        own = maps.search([('user_id', '=', user.id)])
        if own.storytel_account and own.storytel_account != account:
            raise UserError('Filen kommer från ett annat Storytel-konto än det som '
                            'tidigare importerats för personen.')
        if maps.search_count([('storytel_account', '=', account), ('user_id', '!=', user.id)]):
            raise UserError('Det här Storytel-kontot är redan kopplat till en annan person.')

    @api.model
    def _remember_account(self, user, account):
        maps = self.env['clio.reco.person.map'].with_context(**NOLOG)
        own = maps.search([('user_id', '=', user.id)])
        if own:
            own.storytel_account = account
        else:
            maps.create({'user_id': user.id, 'label': user.login, 'storytel_account': account})

    # ------------------------------------------------------------ böcker

    @api.model
    def _catalogue_authors(self, isbns):
        """Författare för ISBN som katalogen redan känner — de behöver inte slås upp."""
        idents = self.env['clio.media.work.identifier'].search(
            [('scheme', '=', 'isbn'), ('value', 'in', isbns)])
        return {i.value: {'author': i.work_id.author, 'year': i.work_id.year}
                for i in idents if i.work_id.author}

    @api.model
    def _import_books(self, user, books):
        importer = self.env['clio.reco.import']
        work_type = importer._work_type('book')
        index = importer._match_index(work_type)
        stats = dict.fromkeys(STATS, 0)
        stats['books'] = len(books)
        for book in books:
            if not book['status']:
                stats['skipped'] += 1
                continue
            work = self._find_work(book)
            if not work:
                # Utan författare går boken inte att matcha säkert: vänta till en senare körning.
                if not book['author']:
                    stats['waiting'] += 1
                    continue
                queued = self._queued(user, book)
                if queued.state == 'ignored':
                    stats['ignored'] += 1
                    continue
                work = queued.resolved_work_id
                if not work:
                    result = matching.match(book['title'], book['author'], index)
                    if result.decision == 'queue':
                        importer._queue(user, self._entry(book), result, work_type)
                        stats['queued'] += 1
                        continue
                    if result.decision == 'match':
                        work = self.env['clio.media.work'].browse(result.work_id)
                    else:
                        work = importer._create_work(
                            dict(book, isbn=next(iter(book['isbns']), ''), genres=[]), work_type)
                        index.append(matching.make_key(work.id, work.name, work.author or ''))
                        stats['new_works'] += 1
            self._add_isbns(work, book['isbns'])
            stats[self._write_reading(user, work, book)] += 1
            # En rad som väntat i kön är löst när boken nu kunde kopplas.
            queued = self._queued(user, book)
            if queued.state == 'pending':
                queued.write({'state': 'accepted', 'resolved_work_id': work.id})
        return stats

    @api.model
    def _entry(self, book):
        return {
            'title': book['title'], 'author': book['author'], 'source': SOURCE,
            'status': book['status'], 'date_read': book['date_read'] or False,
            'date_added': book['date_added'] or False,
        }

    @api.model
    def _queued(self, user, book):
        return self.env['clio.reco.match.queue'].search(
            [('user_id', '=', user.id), ('source', '=', SOURCE),
             ('raw_title', '=', book['title']), ('raw_author', '=', book['author'] or False)], limit=1)

    @api.model
    def _find_work(self, book):
        importer = self.env['clio.reco.import']
        for isbn in book['isbns']:
            work = importer._find_by_isbn(isbn)
            if work:
                return work
        return self.env['clio.media.work']

    @api.model
    def _add_isbns(self, work, isbns):
        """Alla utgåvors ISBN på verket, så att nästa import träffar direkt."""
        importer = self.env['clio.reco.import']
        self.env['clio.media.work.identifier'].create(
            [{'work_id': work.id, 'scheme': 'isbn', 'value': isbn}
             for isbn in isbns if not importer._find_by_isbn(isbn)])

    # ------------------------------------------------------------ läsning

    @api.model
    def _write_reading(self, user, work, book):
        """Skapa eller uppdatera. Returnerar 'new_readings', 'updated' eller 'unchanged'."""
        model = self.env['clio.reco.reading'].with_context(**NOLOG)
        readings = model.search([('user_id', '=', user.id), ('work_id', '=', work.id)],
                                order='date_read desc, id desc')
        reading = readings.filtered(lambda r: r.source == SOURCE)[:1]
        if not reading:
            reading = self._same_reading(readings, book)
        if not reading:
            model.create(dict(
                self._reading_vals(book), user_id=user.id, work_id=work.id, source=SOURCE,
                date_read=book['date_read'] or False, date_added=book['date_added'] or False))
            return 'new_readings'

        vals = {}
        if reading.source == SOURCE:
            new = self._reading_vals(book)
            if reading.status == 'read':
                new['status'] = 'read'  # en läst bok blir aldrig oläst
            new['progress'] = max(reading.progress, new['progress'])
            vals = {k: v for k, v in new.items() if reading[k] != v}
        elif not reading.is_read or (reading.status != 'read' and book['status'] == 'read'):
            vals = self._reading_vals(book)
        # Ett satt läsdatum flyttas aldrig: bokmärket rör sig när man lyssnar igen.
        if book['date_read'] and not reading.date_read and book['date_read'] not in readings.mapped('date_read'):
            vals['date_read'] = book['date_read']
        if not vals:
            return 'unchanged'
        reading.write(vals)
        return 'updated'

    @api.model
    def _same_reading(self, readings, book):
        """Läsning från annan källa som Storytels uppgift gäller, annars tomt.

        Ett tydligt senare eller tidigare datum på en läst bok är en omläsning.
        """
        for reading in readings:
            if (not reading.is_read or not reading.date_read or not book['date_read']
                    or abs(reading.date_read - book['date_read']) <= SAME_READING):
                return reading
        return readings.browse()

    @api.model
    def _reading_vals(self, book):
        return {'status': book['status'], 'format': book['format'], 'progress': book['progress']}
