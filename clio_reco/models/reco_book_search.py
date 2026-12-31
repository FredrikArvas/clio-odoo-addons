"""Lägg till en svensk bok ur Libris. Till Libris skickas sökorden och ISBN, aldrig vem som frågar."""
import logging

from odoo import api, models
from odoo.exceptions import UserError

from ..lib import libris, matching, openlibrary

_logger = logging.getLogger(__name__)


class RecoBookSearch(models.AbstractModel):
    _name = 'clio.reco.book.search'
    _inherit = 'clio.reco.catalogue'
    _description = 'Boksökning i Libris'
    _source_name = 'Libris'
    _type_xmlid = 'clio_media.work_type_book'

    def _remote(self, term):
        return libris.search(term)

    def _unknown(self, rows):
        return [r for r in rows if not self._find(r['isbn']) and not self._find_same(r)]

    def _find(self, isbn):
        work = self.env['clio.reco.import'].sudo()._find_by_isbn(isbn)
        return work if work.work_type_id == self._work_type() else work.browse()

    def _fetch(self, isbn):
        if openlibrary.clean_isbn(isbn) != isbn:
            raise UserError('Boken finns inte.')
        try:
            row = libris.book(isbn)
        except (OSError, ValueError) as error:
            _logger.warning('clio_reco: Libris-uppslag misslyckades: %s', type(error).__name__)
            raise UserError(self._no_answer()) from error
        if not row:
            raise UserError('Boken finns inte.')
        return row

    def _find_same(self, row):
        """Samma huvudtitel och minst ett gemensamt efternamn."""
        title = row['title']
        same = self.env['clio.media.work'].sudo().search(
            [('work_type_id', '=', self._work_type().id),
             '|', ('name', '=ilike', title), ('name', '=ilike', f'{title}:%')])
        authors = matching.author_keys(row['author'])
        return same.filtered(lambda w: authors & matching.author_keys(w.author or ''))[:1]

    def _link(self, work, isbn):
        if not self.env['clio.reco.import'].sudo()._find_by_isbn(isbn):
            self.env['clio.media.work.identifier'].sudo().create(
                {'work_id': work.id, 'scheme': 'isbn', 'value': isbn})

    def _new_values(self, isbn, row):
        return {'name': row['title'], 'author': row['author'], 'year': row['year'],
                'identifier_ids': [(0, 0, {'scheme': 'isbn', 'value': isbn})]}
