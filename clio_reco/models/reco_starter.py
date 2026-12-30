"""Start för en ny filmtittare: några favoriter och några ogillade, sedan tips.

Tipsen bygger på TMDB:s rekommendationer för det personen gillar, så att de
finns även när smakgruppen är tom. Till TMDB skickas söktermer och titlarnas
id, aldrig vem som frågar. En film utanför katalogen läggs till först när
någon väljer eller svarar på den.
"""
import logging

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..lib import matching, similar, tmdb
from .reco_tmdb import REFRESH_AFTER

_logger = logging.getLogger(__name__)

WANTED_LIKES = 3
WANTED_DISLIKES = 2
LIKED_MIN = 4       # betyg som räknas som gillad
DISLIKED_MAX = 2    # betyg som räknas som ogillad
MIN_VOTES = 200     # färre röster på TMDB: för osäkert som tips
SEEDS = 5           # så många av de senaste gillade respektive ogillade används
TIPS = 10
LOCAL_HITS = 8
NO_ANSWER = 'Det går inte att nå TMDB just nu. Försök igen om en stund.'


class ClioMediaWorkSimilar(models.Model):
    _inherit = 'clio.media.work'

    tmdb_similar = fields.Json(string='Rekommendationer från TMDB', copy=False)
    tmdb_similar_at = fields.Datetime(string='Rekommendationer hämtade', copy=False)


class RecoStarter(models.AbstractModel):
    _name = 'clio.reco.starter'
    _description = 'Filmstart och filmtips'

    @api.model
    def _film_type(self):
        return self.env.ref('clio_media.work_type_film')

    @api.model
    def _key(self):
        return self.env['clio.media.work']._tmdb_key()

    # ------------------------------------------------------------ vad personen har sagt

    @api.model
    def _liked_and_disliked(self, person):
        """(gillade, ogillade) filmer, senaste först. "Vill inte se" räknas som ogillad."""
        film = self._film_type()
        context = self.env['clio.reco.engine'].sudo()._default_contexts('film')
        ratings = self.env['clio.reco.rating'].sudo().search(
            [('user_id', '=', person.id), ('context_id', '=', context.id),
             ('work_id.work_type_id', '=', film.id)], order='date desc, id desc')
        unwanted = self.env['clio.reco.skip'].sudo().search(
            [('user_id', '=', person.id), ('is_unwanted', '=', True),
             ('work_id.work_type_id', '=', film.id)], order='id desc')
        liked = ratings.filtered(lambda r: r.score >= LIKED_MIN).work_id
        disliked = ratings.filtered(lambda r: r.score <= DISLIKED_MAX).work_id | unwanted.work_id
        return liked, disliked

    @api.model
    def _answered(self, person):
        """Verk som personen redan har något på: dem tipsar vi inte om."""
        domain = [('user_id', '=', person.id)]
        return (self.env['clio.reco.rating'].sudo().search(domain).work_id
                | self.env['clio.reco.skip'].sudo().search(domain).work_id
                | self.env['clio.reco.reading'].sudo().search(domain).work_id)

    # ------------------------------------------------------------ sökning

    @api.model
    def _search(self, term):
        """{'local': filmer i katalogen, 'remote': träffar hos TMDB, 'error': text}."""
        Work = self.env['clio.media.work'].sudo()
        film = self._film_type()
        local = Work.search(
            [('work_type_id', '=', film.id), '|', ('name', 'ilike', term),
             ('title_en', 'ilike', term)], order='tmdb_votes desc, name', limit=LOCAL_HITS)
        found = {'local': local, 'remote': [], 'error': False}
        key = self._key()
        if not key or len(term) < 2:
            return found
        try:
            rows = tmdb.search(term, 'film', key)
        except (OSError, ValueError) as error:
            _logger.warning('clio_reco: TMDB-sökning misslyckades: %s', type(error).__name__)
            return dict(found, error=NO_ANSWER)
        known = set(Work.search([('work_type_id', '=', film.id),
                                 ('tmdb_id', 'in', [r['tmdb_id'] for r in rows])]).mapped('tmdb_id'))
        blocked = self.env['clio.reco.blocked']._keys(film)
        found['remote'] = [r for r in rows if r['tmdb_id'] not in known
                           and matching.title_keys(r['title'])[0] not in blocked]
        return found

    # ------------------------------------------------------------ lägga till

    @api.model
    def _add(self, tmdb_id):
        """Filmen med detta TMDB-id, ur katalogen eller nyskapad.

        Bara id:t kommer utifrån; allt annat hämtas från TMDB.
        """
        Work = self.env['clio.media.work'].sudo()
        film = self._film_type()
        work = Work.search([('work_type_id', '=', film.id), ('tmdb_id', '=', tmdb_id)], limit=1)
        if work:
            return work
        key = self._key()
        if not key or tmdb_id <= 0:
            raise UserError(NO_ANSWER)
        try:
            row = tmdb.summary(tmdb_id, 'film', key)
        except (OSError, ValueError, KeyError) as error:
            _logger.warning('clio_reco: TMDB-uppslag misslyckades: %s', type(error).__name__)
            raise UserError(NO_ANSWER) from error
        title_key = matching.title_keys(row['title'])[0]
        if not title_key or title_key in self.env['clio.reco.blocked']._keys(film):
            raise UserError('Den titeln går inte att lägga till.')
        # Samma film kan redan finnas utan TMDB-id, t.ex. från en inläst historik.
        same = Work.search([('work_type_id', '=', film.id), ('tmdb_id', '=', 0),
                            ('name', '=ilike', row['title'])])
        work = same.filtered(lambda w: not w.year or not row['year'] or w.year == row['year'])[:1]
        if work:
            work.tmdb_id = tmdb_id
        else:
            work = Work.create({'name': row['title'], 'work_type_id': film.id,
                                'year': row['year'] or False, 'tmdb_id': tmdb_id,
                                'tmdb_votes': row['votes']})
        try:
            work._tmdb_fetch(key)
        except (OSError, ValueError) as error:
            # Filmen finns; resten hämtar den schemalagda körningen.
            _logger.warning('clio_reco: detaljer för verk %s dröjer: %s',
                            work.id, type(error).__name__)
        if not work.exists():
            raise UserError('Den titeln går inte att lägga till.')
        return work

    # ------------------------------------------------------------ tips

    @api.model
    def _similar(self, work, key):
        """TMDB:s rekommendationer för verket, sparade på det."""
        work = work.sudo()
        stale = fields.Datetime.now() - REFRESH_AFTER
        if work.tmdb_similar_at and work.tmdb_similar_at >= stale:
            return work.tmdb_similar or []
        rows = tmdb.recommendations(work.tmdb_id, 'film', key)
        work.write({'tmdb_similar': rows, 'tmdb_similar_at': fields.Datetime.now()})
        return rows

    @api.model
    def _tips(self, person, count=TIPS, skip_ids=()):
        """{'tips': [dict], 'error': text}. Filmer i katalogen kommer först.

        Varje tips har 'tmdb_id', 'title', 'year', 'poster_path', 'because'
        (titlar) och 'work' (katalogens verk, tomt om filmen inte finns där).
        """
        Work = self.env['clio.media.work'].sudo()
        liked, disliked = self._liked_and_disliked(person)
        key = self._key()
        seeds, error = {}, False
        for name, works in (('liked', liked), ('disliked', disliked)):
            seeds[name] = []
            for work in works.filtered('tmdb_id')[:SEEDS]:
                if not key:
                    error = NO_ANSWER
                    break
                try:
                    seeds[name].append((work.name, self._similar(work, key)))
                except (OSError, ValueError) as problem:
                    _logger.warning('clio_reco: rekommendationer för verk %s saknas: %s',
                                    work.id, type(problem).__name__)
                    error = NO_ANSWER
        ranked = similar.rank(seeds['liked'], seeds['disliked'], MIN_VOTES)
        film = self._film_type()
        local = {w.tmdb_id: w for w in Work.search(
            [('work_type_id', '=', film.id), ('tmdb_id', 'in', [r['tmdb_id'] for r in ranked])])}
        answered = self._answered(person)
        done = set(answered.filtered(lambda w: w.work_type_id == film).mapped('tmdb_id'))
        blocked = self.env['clio.reco.blocked']._keys(film)
        never = self.env['clio.reco.engine']._disliked_genres(person)[0]
        never_names = {name.lower() for name in never.mapped('name')}
        names = self._genre_names(key) if never_names else {}
        done |= set(skip_ids)
        tips = []
        for row in ranked:
            work = local.get(row['tmdb_id'], Work)
            if (row['tmdb_id'] in done or work & answered or work.genre_ids & never
                    or matching.title_keys(row['title'])[0] in blocked
                    or never_names & {names.get(i, '').lower() for i in row['genre_ids']}):
                continue
            tips.append(dict(row, work=work))
        tips.sort(key=lambda t: not t['work'])   # stabil: ordningen behålls i övrigt
        return {'tips': tips[:count], 'error': error}

    @api.model
    def _genre_names(self, key):
        try:
            return tmdb.genre_names('movie', key) if key else {}
        except (OSError, ValueError) as error:
            _logger.warning('clio_reco: genrelistan saknas: %s', type(error).__name__)
            return {}
