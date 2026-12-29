"""Import av Goodreads bibliotekscsv för en person. Går att köra om: inget dubbleras.

Metoderna börjar med ``_`` och nås därför inte via RPC. Anroparen ansvarar för
att kontrollera att den inloggade får importera åt personen.
"""
import logging

from odoo import api, models
from odoo.exceptions import UserError

from ..lib import goodreads, matching

_logger = logging.getLogger(__name__)

SOURCE = 'goodreads'
MAX_BYTES = 5 * 1024 * 1024

STATS = ('books', 'new_readings', 'updated', 'unchanged', 'new_works', 'queued',
         'ignored', 'ratings', 'kept_ratings')


class RecoGoodreads(models.AbstractModel):
    _name = 'clio.reco.goodreads'
    _description = 'Goodreads-import'

    @api.model
    def _import_file(self, user, content, dry_run=True):
        """Importera (eller förhandsvisa) en export. Returnerar antal per utfall."""
        if len(content) > MAX_BYTES:
            raise UserError('Filen är för stor för att vara en Goodreads-export.')
        try:
            books = goodreads.parse(content)
        except goodreads.GoodreadsError as error:
            raise UserError(str(error)) from error
        self = self.sudo()
        stats = self.env['clio.reco.import']._run_preview(
            lambda: self._import_books(user, books), dry_run)
        _logger.info('clio_reco: Goodreads-import (dry_run=%s) %s', dry_run, stats)
        return stats

    @api.model
    def _import_books(self, user, books):
        importer = self.env['clio.reco.import']
        work_type = importer._work_type('book')
        index = importer._match_index(work_type)
        stats = dict.fromkeys(STATS, 0)
        stats['books'] = len(books)
        for book in books:
            queued = self._queued(user, book)
            work = self._find_work(book)
            if not work:
                if queued.state == 'ignored':
                    stats['ignored'] += 1
                    continue
                work = queued.resolved_work_id
            if not work:
                result = matching.match(book['title'], book['author'], index)
                if result.decision == 'queue':
                    importer._queue(user, book, result, work_type)
                    stats['queued'] += 1
                    continue
                if result.decision == 'match':
                    work = self.env['clio.media.work'].browse(result.work_id)
                else:
                    work = importer._create_work(book, work_type)
                    index.append(matching.make_key(work.id, work.name, work.author or ''))
                    stats['new_works'] += 1
            self._add_isbns(work, book['isbns'])
            written = importer._write_entry(user, work, book)
            stats[written['outcome']] += 1
            if book['rating']:
                stats['ratings' if written['rating'] else 'kept_ratings'] += 1
            if queued.state == 'pending':
                queued.write({'state': 'accepted', 'resolved_work_id': work.id})
        return stats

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
        """Båda ISBN-formerna på verket, så att nästa import träffar direkt."""
        importer = self.env['clio.reco.import']
        self.env['clio.media.work.identifier'].create(
            [{'work_id': work.id, 'scheme': 'isbn', 'value': isbn}
             for isbn in isbns if not importer._find_by_isbn(isbn)])
