"""Vilka nycklar ett verk skickas med, och vilket lokalt verk nycklarna avser."""
import re
from collections import defaultdict

from odoo import api, models
from odoo.addons.clio_reco.lib import matching

from ..lib import isbn

FOUND = 'found'
MISSING = 'missing'
AMBIGUOUS = 'ambiguous'


def _title_key(title):
    return matching.title_keys(title)[0]


def _author_signatures(author):
    """{(förnamnets initial, efternamn)} för varje upphovsperson."""
    if not matching.author_keys(author):
        return set()
    parts = re.split(r'\s*(?:&| och | and |;)\s*', matching.author_display(author))
    words = [matching._fold(part).split() for part in parts]
    return {(name[0][0] if len(name) > 1 else '', name[-1]) for name in words if name}


def _positive_int(value):
    return value if type(value) is int and value > 0 else 0


class ClioRecoFederationMatcher(models.AbstractModel):
    _name = 'clio.reco.federation.matcher'
    _description = 'Federation: verkens nycklar och matchning'

    @api.model
    def _work_keys(self, work):
        work = work.sudo()
        return {
            'type': work.work_type_id.code,
            'tmdb': work.tmdb_id or False,
            'isbn': sorted({isbn.to_isbn13(identifier.value)
                            for identifier in work.identifier_ids
                            if identifier.scheme == 'isbn'} - {None}),
            'titles': [title for title in (work.name, work.title_en) if title],
            'author': work.author or False,
        }

    @api.model
    def _match_works(self, keys_list):
        """[(verk eller tomt, FOUND | MISSING | AMBIGUOUS)] i samma ordning.

        Nycklarna kommer från en annan databas: fel form räknas som saknad nyckel.
        En nyckelnivå med flera träffar stoppar; svagare nycklar prövas inte.
        """
        title_index = {}
        return [self._match_one(keys, title_index) for keys in keys_list]

    def _match_one(self, keys, title_index):
        works = self.env['clio.media.work'].sudo()
        keys = keys if isinstance(keys, dict) else {}
        code = keys.get('type')
        work_type = code and isinstance(code, str) and self.env['clio.media.work.type'].sudo(
            ).search([('code', '=', code)], limit=1)
        if not work_type:
            return works, MISSING
        for level in (self._by_tmdb, self._by_isbn):
            found = level(keys, work_type)
            if found:
                break
        else:
            found = self._by_title(keys, work_type, title_index)
        if len(found) == 1:
            return found, FOUND
        return works, AMBIGUOUS if found else MISSING

    def _by_tmdb(self, keys, work_type):
        works = self.env['clio.media.work'].sudo()
        tmdb = _positive_int(keys.get('tmdb'))
        if not tmdb:
            return works
        return works.search([('tmdb_id', '=', tmdb), ('work_type_id', '=', work_type.id)])

    def _by_isbn(self, keys, work_type):
        values = keys.get('isbn')
        wanted = set()
        for value in values if isinstance(values, list) else []:
            wanted |= isbn.variants(value)
        if not wanted:
            return self.env['clio.media.work'].sudo()
        identifiers = self.env['clio.media.work.identifier'].sudo().search(
            [('scheme', '=', 'isbn'), ('value', 'in', sorted(wanted)),
             ('work_id.work_type_id', '=', work_type.id)])
        return identifiers.work_id

    def _by_title(self, keys, work_type, title_index):
        """Exakt titel och samma upphovsperson. Utan upphovsperson ingen träff."""
        works = self.env['clio.media.work'].sudo()
        titles, author = keys.get('titles'), keys.get('author')
        if not isinstance(titles, list) or not isinstance(author, str):
            return works
        authors = _author_signatures(author)
        if not authors:
            return works
        if work_type.id not in title_index:
            title_index[work_type.id] = self._title_index(work_type)
        candidates = set()
        for title in titles:
            if isinstance(title, str):
                candidates |= title_index[work_type.id].get(_title_key(title), set())
        tmdb = _positive_int(keys.get('tmdb'))
        return works.browse(sorted(candidates)).filtered(
            lambda work: authors & _author_signatures(work.author)
            # Två olika TMDB-nummer är två olika filmer med samma namn.
            and not (tmdb and work.tmdb_id and work.tmdb_id != tmdb))

    def _title_index(self, work_type):
        index = defaultdict(set)
        rows = self.env['clio.media.work'].sudo().search_read(
            [('work_type_id', '=', work_type.id)], ['name', 'title_en'])
        for row in rows:
            for title in (row['name'], row['title_en']):
                key = _title_key(title or '')
                if key:
                    index[key].add(row['id'])
        return index
