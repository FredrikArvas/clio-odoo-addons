"""Odoo-lager runt lib.engine_core: hämtar signaler (sudo), filtrerar
kandidater och returnerar rena siffror. Inga råbetyg lämnar motorn."""
import logging
from dataclasses import replace

from odoo import api, models
from odoo.exceptions import AccessError, UserError

from ..lib import engine_core, hidden_test
from .reco_reading import READ_STATUSES

_logger = logging.getLogger(__name__)

PARAM_PREFIX = 'clio_reco.'
WORK_TYPE_CODES = {'book': ['book'], 'film': ['film', 'series']}


class RecoEngine(models.AbstractModel):
    _name = 'clio.reco.engine'
    _description = 'Smakrådgivare — rekommendationsmotor'

    @api.model
    def recommend(self, persons, kind='book', genres=None, unread_mode='none',
                  max_readers=1, contexts=None, limit=8):
        """Topp-lista för gruppen `persons`.

        Returnerar dict: recommendations (lista av dict med work_id m.m.),
        twins (lista av dict med anonymiserad info), stats.
        """
        if not persons:
            raise UserError('Välj minst en person.')
        self._check_allowed(persons)
        if (persons - self.env.user).sudo().filtered('reco_is_opted_out'):
            raise UserError('Någon av de valda deltar inte i andras förslag.')
        params = self._params(limit)
        # Referensdata: portal och interna utan kuratorroll saknar egen läsrätt.
        contexts = (contexts or self._default_contexts(kind)).sudo()
        if any(c.is_sensitive for c in contexts):
            raise UserError('Känsliga sammanhang ingår aldrig i smakjämförelsen.')
        types = self._types(kind)

        others = self.env['clio.reco.group']._comparable_users(persons) - persons
        signals, other_keys = self._all_signals(persons, others, contexts, types)
        twins = engine_core.find_twins(signals, persons.ids, other_keys, params)
        read_by, wished_by = self._group_reading_state(persons, types, signals)
        candidates = self._candidates(twins, signals, types, genres, read_by,
                                      unread_mode, max_readers)
        # Det någon i gruppen inte vill läsa eller se föreslås inte.
        candidates -= self.env['clio.reco.skip'].sudo().search(
            [('user_id', 'in', persons.ids), ('is_unwanted', '=', True)]).work_id
        never, avoid = self._disliked_genres(persons)
        candidates = candidates.filtered(lambda w: not w.genre_ids & never)
        genres_by_work = self._genres_by_work(candidates | self._works_in(signals, persons))
        avoided = {w.id for w in candidates if w.genre_ids & avoid}
        recs = engine_core.rank(signals, persons.ids, twins, candidates.ids,
                                genres_by_work, params, wished=set(wished_by),
                                avoided=avoided)
        return {
            'recommendations': [self._rec_dict(r, read_by, wished_by, twins, signals) for r in recs],
            'twins': [self._twin_dict(t) for t in twins],
            'stats': {
                'persons': len(persons),
                'comparable': len(other_keys),
                'twins': len(twins),
                'candidates': len(candidates),
                'group_signals': sum(len(signals.get(p, {})) for p in persons.ids),
            },
        }

    # ------------------------------------------------------------ gömt-bok-test

    @api.model
    def liked_work_ids(self, kind='book'):
        """Verk som den inloggade har gillat (betyg ≥ 4) eller läst utan betyg."""
        types = self._types(kind)
        signals = self._signals(self.env.user, self._default_contexts(kind), types)
        return sorted(engine_core.liked_set(signals[self.env.user.id]))

    @api.model
    def hidden_test(self, work_ids, kind='book'):
        """Göm ett verk i taget och sök efter det.

        Gäller alltid bara den inloggade: testet ska inte kunna avslöja vad
        någon annan har läst. Returnerar en dict per verk med plats i motorns
        rankning och i en ren popularitetslista (None = hittades inte).
        """
        person = self.env.user
        if set(work_ids) - set(self.liked_work_ids(kind)):
            raise UserError('Du kan bara testa verk som du själv har gillat.')
        types = self._types(kind)
        others = self.env['clio.reco.group']._comparable_users(person) - person
        signals, other_keys = self._all_signals(
            person, others, self._default_contexts(kind), types)
        read_by, wished_by = self._group_reading_state(person, types, signals)
        works = self.env['clio.media.work'].sudo().browse(
            sorted({w for per_work in signals.values() for w in per_work}))
        genres_by_work = self._genres_by_work(works)
        params = self._params(None)
        return [self._hide_and_seek(work_id, person, other_keys, signals, types, read_by,
                                    wished_by, genres_by_work, params)
                for work_id in work_ids]

    def _hide_and_seek(self, work_id, person, other_keys, signals, types, read_by,
                       wished_by, genres_by_work, params):
        masked = hidden_test.hide_work(signals, person.ids, work_id)
        read = {w: n for w, n in read_by.items() if w != work_id}
        twins = engine_core.find_twins(masked, person.ids, other_keys, params)
        candidates = self._candidates(twins, masked, types, None, read, 'none', 0)
        recs = engine_core.rank(
            masked, person.ids, twins, candidates.ids, genres_by_work,
            replace(params, limit=max(1, len(candidates))),
            wished=set(wished_by) - {work_id})
        ranked = [r.work for r in recs]
        position = hidden_test.position_of(ranked, work_id)
        popular = hidden_test.popularity_order(masked, other_keys, set(read))
        hit = recs[position - 1] if position else None
        return {
            'work_id': work_id,
            'position': position,
            'ranked': len(ranked),
            'popularity_position': hidden_test.position_of(popular, work_id),
            'liker_count': hit.liker_count if hit else 0,
            'miss_reason': None if position else hidden_test.miss_reason(masked, twins, work_id),
        }

    @api.model
    def _types(self, kind):
        return self.env['clio.media.work.type'].sudo().search(
            [('code', 'in', WORK_TYPE_CODES[kind])])

    # ------------------------------------------------------------ behörighet

    @api.model
    def _check_allowed(self, persons):
        user = self.env.user
        if user.has_group('clio_reco.group_clio_reco_manager') or self.env.su:
            return
        allowed = self.env['clio.reco.group']._comparable_users(user) | user
        if persons - allowed:
            raise AccessError('Du kan bara jämföra dig med personer i dina smakgrupper.')

    # ------------------------------------------------------------ parametrar

    @api.model
    def _param(self, key, default, cast=float):
        value = self.env['ir.config_parameter'].sudo().get_param(PARAM_PREFIX + key)
        try:
            return cast(value) if value not in (None, False, '') else default
        except (TypeError, ValueError):
            _logger.warning('clio_reco: ogiltig parameter %s=%r, använder %r', key, value, default)
            return default

    @api.model
    def _params(self, limit):
        return engine_core.EngineParams(
            min_overlap=self._param('min_overlap', 5, int),
            shrinkage=self._param('shrinkage', 10.0),
            pearson_weight=self._param('pearson_weight', 0.6),
            min_twin_likes=self._param('min_twin_likes', 2, int),
            genre_penalty=self._param('genre_penalty', 0.5),
            genre_boost=self._param('genre_boost', 0.3),
            damping=self._param('damping', 0.05),
            wished_boost=self._param('wished_boost', 0.1),
            limit=max(1, min(int(limit or 8), 20)),
        )

    @api.model
    def _default_contexts(self, kind):
        xmlid = 'clio_reco.context_bokbetyg' if kind == 'book' else 'clio_reco.context_filmbetyg'
        return self.env.ref(xmlid).sudo()

    # ------------------------------------------------------------ signaler

    @api.model
    def _all_signals(self, persons, others, contexts, types):
        """(signaler, nycklar att jämföra gruppen med).

        Nycklarna är användar-id för lokala personer och strängar för
        personer som kommer utifrån (se `_external_signals`).
        """
        signals = self._signals(persons | others, contexts, types)
        external = self._external_signals(persons, contexts, types)
        signals.update(external)
        return signals, others.ids + sorted(external)

    @api.model
    def _external_signals(self, persons, contexts, types):
        """{nyckel: {work_id: Signal}} för personer utan konto här. Utbyggnadspunkt."""
        return {}

    @staticmethod
    def _five_point(score, low, high):
        """Betyg på skalan low–high uttryckt på 1–5."""
        return 1 + 4 * (score - low) / (high - low) if high > low else 3.0

    @api.model
    def _signals(self, users, contexts, types):
        """{user_id: {work_id: Signal}}. Explicit betyg skriver över implicit läsning."""
        implicit_score = self._param('implicit_score', 4.0)
        implicit_weight = self._param('implicit_weight', 0.4)
        signals = {u: {} for u in users.ids}
        readings = self.env['clio.reco.reading'].sudo().search_read([
            ('user_id', 'in', users.ids), ('work_type_id', 'in', types.ids),
            ('status', '=', 'read'), ('is_hidden_signal', '=', False),
        ], ['user_id', 'work_id', 'progress', 'episode_count'])
        for row in readings:
            weight = implicit_weight * self._implicit_factor(row)
            signals[row['user_id'][0]][row['work_id'][0]] = engine_core.Signal(
                implicit_score, weight, False)
        ratings = self.env['clio.reco.rating'].sudo().search_read([
            ('user_id', 'in', users.ids), ('context_id', 'in', contexts.ids),
            ('work_id.work_type_id', 'in', types.ids), ('consent', '!=', 'withdrawn'),
        ], ['user_id', 'work_id', 'score', 'context_id'])
        scales = {c.id: (c.scale_min, c.scale_max) for c in contexts}
        for row in ratings:
            low, high = scales[row['context_id'][0]]
            score = self._five_point(row['score'], low, high)
            signals[row['user_id'][0]][row['work_id'][0]] = engine_core.Signal(score, 1.0, True)
        return signals

    @staticmethod
    def _implicit_factor(row):
        """Mer sett/läst ⇒ starkare (0,5–1,5). Utan uppgift: 1,0."""
        progress = row.get('progress') or 0.0
        episodes = row.get('episode_count') or 0
        factor = 1.0
        if progress:
            factor = 0.5 + min(progress, 100.0) / 100.0
        if episodes:
            factor = max(factor, min(1.5, 0.5 + episodes / 10.0))
        return factor

    @api.model
    def _group_reading_state(self, persons, types, signals):
        """{work_id: antal i P som läst}, {work_id: antal i P som vill läsa}."""
        read_by, wished_by = {}, {}
        rows = self.env['clio.reco.reading'].sudo().search_read([
            ('user_id', 'in', persons.ids), ('work_type_id', 'in', types.ids),
        ], ['user_id', 'work_id', 'status'])
        not_read = {(s.user_id.id, s.work_id.id) for s in
                    self.env['clio.reco.skip'].sudo().search([('user_id', 'in', persons.ids)])}
        seen = set()
        for row in rows:
            key = (row['user_id'][0], row['work_id'][0])
            if key in not_read:
                continue
            if row['status'] in READ_STATUSES and key not in seen:
                seen.add(key)
                read_by[key[1]] = read_by.get(key[1], 0) + 1
            elif row['status'] == 'to-read':
                wished_by[key[1]] = wished_by.get(key[1], 0) + 1
        for person in persons.ids:
            for work_id, signal in signals.get(person, {}).items():
                if signal.is_explicit and (person, work_id) not in seen:
                    seen.add((person, work_id))
                    read_by[work_id] = read_by.get(work_id, 0) + 1
        return read_by, wished_by

    @api.model
    def _candidates(self, twins, signals, types, genres, read_by, unread_mode, max_readers):
        twin_works = set()
        for twin in twins:
            twin_works |= set(signals.get(twin.person, {}))
        allowed_readers = 0 if unread_mode == 'none' else max(1, int(max_readers or 1))
        ids = [w for w in twin_works if read_by.get(w, 0) <= allowed_readers]
        domain = [('id', 'in', ids), ('work_type_id', 'in', types.ids)]
        if genres:
            domain.append(('genre_ids', 'child_of', genres.ids))
        return self.env['clio.media.work'].sudo().search(domain)

    @api.model
    def _disliked_genres(self, persons):
        """(aldrig, helst inte) för gruppen: det räcker att en person har valt det."""
        never = persons._reco_genres('never')
        return never, persons._reco_genres('avoid') - never

    @api.model
    def _works_in(self, signals, persons):
        ids = set()
        for person in persons.ids:
            ids |= set(signals.get(person, {}))
        return self.env['clio.media.work'].sudo().browse(list(ids))

    @api.model
    def _genres_by_work(self, works):
        return {w.id: tuple(w.genre_ids.ids) for w in works}

    # ------------------------------------------------------------ utdata

    @api.model
    def _rec_dict(self, rec, read_by, wished_by, twins, signals):
        likers = [t for t in twins
                  if signals.get(t.person, {}).get(rec.work)
                  and signals[t.person][rec.work].score >= engine_core.LIKE_THRESHOLD]
        named = self.env['res.users'].sudo().browse(
            [t.person for t in likers if isinstance(t.person, int)]).filtered(
            'reco_show_as_twin')
        # Ett ensamt betyg utifrån är ingen summering: snittet skulle vara själva betyget.
        is_single_external = rec.rater_count == 1 and any(
            not isinstance(t.person, int) for t in likers)
        return {
            'work_id': rec.work,
            'score': rec.score,
            'liker_count': rec.liker_count,
            'rater_count': rec.rater_count,
            'twin_avg': False if is_single_external else rec.twin_avg,
            'confidence': rec.confidence,
            'is_relaxed': rec.is_relaxed,
            'read_in_group': read_by.get(rec.work, 0),
            'wished_in_group': wished_by.get(rec.work, 0),
            'mean_overlap': round(sum(t.overlap for t in likers) / len(likers), 1) if likers else 0,
            'mean_similarity': round(sum(t.similarity for t in likers) / len(likers), 3) if likers else 0,
            'twin_names': named.mapped('name'),
        }

    @api.model
    def _twin_dict(self, twin):
        name = False
        if isinstance(twin.person, int):
            user = self.env['res.users'].sudo().browse(twin.person)
            name = user.name if user.reco_show_as_twin else False
        return {
            'name': name,
            'similarity': round(twin.similarity, 3),
            'overlap': twin.overlap,
            'pearson': round(twin.pearson, 3),
            'jaccard': round(twin.jaccard, 3),
        }
