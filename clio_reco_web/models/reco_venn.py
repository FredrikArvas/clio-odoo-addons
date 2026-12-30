"""Underlaget till "Var möts vi?": två personers gillade titlar per genregrupp.

Gillad = eget betyg 4 eller 5. En läsning utan betyg räknas inte. Den andras
titlar och genreval lämnas bara ut om personen slagit på reco_show_likes.
"""
from odoo import api, models
from odoo.addons.clio_reco.lib import engine_core
from odoo.exceptions import AccessError

# Medietyp -> (verkstyp i motorn, genregrupper ur clio_media/models/genre_tree.py)
MEDIA = {
    'film': ('film', (
        'Drama', 'Deckare & thriller', 'Action, äventyr & krig', 'Sci-fi, fantasy & skräck',
        'Komedi', 'Melodram & såpa', 'Romantik', 'Historiskt drama', 'Barn, ungdom & familj',
        'Dokumentär & verklighet', 'Musik & konst')),
    'fiction': ('book', (
        'Skönlitteratur', 'Deckare & thriller', 'Historiskt drama', 'Sci-fi, fantasy & skräck',
        'Romantik', 'Komedi', 'Drama', 'Action, äventyr & krig', 'Barn, ungdom & familj',
        'Melodram & såpa')),
    'fact': ('book', (
        'Biografi & memoarer', 'Historia, vetenskap & teknik', 'Samhälle & ekonomi',
        'Natur & fritid', 'Religion & filosofi', 'Hälsa & personlig utveckling',
        'Musik & konst')),
}
DEFAULT_MEDIA = 'film'
CHOICE_LETTERS = {'like': 'G', 'avoid': 'H', 'never': 'A'}
START_RINGS = 3


class RecoVenn(models.AbstractModel):
    _name = 'clio.reco.venn'
    _description = 'Smakrådgivare — Var möts vi?'

    @api.model
    def _partners(self, person):
        """Gruppkamrater som går att välja: aktiva, inga maskinkonton, deltar."""
        groups = self.env['clio.reco.group'].sudo().search([('member_ids', 'in', person.ids)])
        return groups.member_ids.filtered(
            lambda u: u.active and not u.reco_is_machine and not u.reco_is_opted_out
            and u.id != person.id).sorted('name')

    @api.model
    def _data(self, person, other, media):
        """Allt diagrammet behöver. `other` måste finnas bland _partners(person)."""
        if other.id not in self._partners(person).ids:
            raise AccessError('Personen går inte att jämföra med.')
        kind, names = MEDIA[media]
        is_shared = other.sudo().reco_show_likes
        liked = self._liked(person | other if is_shared else person, kind)
        mine, theirs = liked.get(person.id, set()), liked.get(other.id, set())
        items, without_genre = self._items(mine, theirs, names)
        counts = {name: 0 for name in names}
        for item in items:
            for name in item['g']:
                counts[name] += 1
        used = [name for name in names if counts[name]]
        return {
            'me': {'name': person.sudo().name, 'choices': self._choices(person)},
            'other': {'name': other.sudo().name, 'shares': is_shared,
                      'choices': self._choices(other) if is_shared else {}},
            'genres': used,
            'start': sorted(used, key=lambda n: -counts[n])[:START_RINGS],
            'items': items,
            'without_genre': without_genre,
        }

    def _liked(self, users, kind):
        engine = self.env['clio.reco.engine'].sudo()
        signals = engine._signals(users, engine._default_contexts(kind), engine._types(kind))
        return {user_id: {work_id for work_id, signal in per_work.items()
                          if signal.is_explicit and signal.score >= engine_core.LIKE_THRESHOLD}
                for user_id, per_work in signals.items()}

    def _items(self, mine, theirs, names):
        """(titlar med genregrupp bland `names`, antal gillade som saknar genre)."""
        by_key = {name.casefold(): name for name in names}
        works = self.env['clio.media.work'].sudo().with_context(lang=None).browse(
            sorted(mine | theirs))
        items, without_genre = [], 0
        for work in works:
            if not work.genre_ids:
                without_genre += 1
                continue
            groups = {by_key.get((g.parent_id or g).name.casefold()) for g in work.genre_ids}
            groups.discard(None)
            if groups:
                items.append({'t': work.name, 'g': sorted(groups),
                              'me': work.id in mine, 'other': work.id in theirs})
        return sorted(items, key=lambda i: i['t'].casefold()), without_genre

    def _choices(self, user):
        """{gruppnamn: 'G' | 'H' | 'A'} för personens val på grupper."""
        user = user.sudo().with_context(lang=None)
        return {genre.name: letter
                for choice, letter in CHOICE_LETTERS.items()
                for genre in user[f'reco_genre_{choice}_ids'] if not genre.parent_id}
