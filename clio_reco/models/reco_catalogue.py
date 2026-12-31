"""Sök i katalogen och hos en extern källa, och lägg till det som väljs.

Gemensamt för filmer (TMDB, reco_starter) och böcker (Libris, reco_book_search).
Bara källans id tas emot utifrån; allt annat hämtas från källan. Ett verk
utanför katalogen skapas först när någon väljer eller svarar på det.
"""
import logging

from odoo import api, models
from odoo.exceptions import UserError

from ..lib import matching

_logger = logging.getLogger(__name__)

LOCAL_HITS = 8
NOT_ADDABLE = 'Den titeln går inte att lägga till.'


class RecoCatalogue(models.AbstractModel):
    _name = 'clio.reco.catalogue'
    _description = 'Katalog med extern källa'

    # Källan sätter de här.
    _source_name = ''
    _type_xmlid = ''

    @api.model
    def _work_type(self):
        return self.env.ref(self._type_xmlid)

    @api.model
    def _no_answer(self):
        return f'Det går inte att nå {self._source_name} just nu. Försök igen om en stund.'

    @api.model
    def _search(self, term):
        """{'local': verk i katalogen, 'remote': träffar hos källan, 'error': text}."""
        found = {'local': self._local(term), 'remote': [], 'error': False}
        if len(term) < 2 or not self._is_available():
            return found
        try:
            rows = self._remote(term)
        except (OSError, ValueError) as error:
            _logger.warning('clio_reco: sökning hos %s misslyckades: %s',
                            self._source_name, type(error).__name__)
            return dict(found, error=self._no_answer())
        blocked = self.env['clio.reco.blocked']._keys(self._work_type())
        found['remote'] = [r for r in self._unknown(rows)
                           if matching.title_keys(r['title'])[0] not in blocked]
        return found

    @api.model
    def _add(self, key):
        """Verket med detta id hos källan, ur katalogen eller nyskapat."""
        work = self._find(key)
        if work:
            return work
        row = self._fetch(key)
        title_key = matching.title_keys(row['title'])[0]
        if not title_key or title_key in self.env['clio.reco.blocked']._keys(self._work_type()):
            raise UserError(NOT_ADDABLE)
        # Samma verk kan redan finnas utan id:t, t.ex. från en inläst historik.
        work = self._find_same(row)
        if work:
            self._link(work, key)
        else:
            work = self.env['clio.media.work'].sudo().create(
                dict(self._new_values(key, row), work_type_id=self._work_type().id))
        self._enrich(work)
        if not work.exists():
            raise UserError(NOT_ADDABLE)
        return work

    # ------------------------------------------------------------ fylls i per källa

    def _is_available(self):
        return True

    def _local(self, term):
        return self.env['clio.media.work'].sudo().search(
            [('work_type_id', '=', self._work_type().id), ('name', 'ilike', term)], limit=LOCAL_HITS)

    def _remote(self, term):
        """Källans träffar, var och en med minst 'title'."""
        raise NotImplementedError

    def _unknown(self, rows):
        """Träffarna som inte redan finns i katalogen."""
        raise NotImplementedError

    def _find(self, key):
        raise NotImplementedError

    def _fetch(self, key):
        """Källans rad för id:t, annars UserError."""
        raise NotImplementedError

    def _find_same(self, row):
        raise NotImplementedError

    def _link(self, work, key):
        raise NotImplementedError

    def _new_values(self, key, row):
        raise NotImplementedError

    def _enrich(self, work):
        """Hämta mer om verket direkt, om källan har mer att ge."""
