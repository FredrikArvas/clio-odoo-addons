"""Betygskön: urval och svar, gemensamt för portal och backoffice.

Alla metoder börjar med `_` så att de inte går att anropa via RPC. Skrivningar
sker som den inloggade. sudo() används bara för att läsa verk och för att räkna
ihop vad gruppen gjort; inga namn eller enskilda betyg lämnar modellen.
"""
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from ..lib import queue
from .reco_engine import WORK_TYPE_CODES
from .reco_reading import NOT_SEEN

WISH = 'wish'
NOT_READ = 'not_read'
UNWANTED = 'unwanted'
SEARCH_LIMIT = 20
MIN_SEARCH_LENGTH = 2


class RecoQueue(models.AbstractModel):
    _name = 'clio.reco.queue'
    _description = 'Betygskö'

    # ------------------------------------------------------------ urval

    @api.model
    def _queue(self, person, kind='book', skip_ids=(), count=queue.ROUND_SIZE):
        """Nästa omgång: lista av {'work_id', 'is_read'}."""
        self._check_person(person)
        types = self.env['clio.reco.engine'].sudo()._types(kind)
        own_unrated, own_known = self._own_state(person, kind, types)
        picked = queue.select(own_unrated, self._group_works(person, kind, types, own_known),
                              skip=set(skip_ids), count=count)
        read = set(own_unrated)
        return [{'work_id': w, 'is_read': w in read} for w in picked]

    def _counts(self, person, kind='book'):
        """Antal egna betyg, kvar i kön, kvar i katalogen och markerade som inte sedda."""
        self._check_person(person)
        types = self.env['clio.reco.engine'].sudo()._types(kind)
        own_unrated, own_known = self._own_state(person, kind, types)
        group_works = self._group_works(person, kind, types, own_known)
        rated, skipped = self._rated_and_skipped(person, kind, types)
        total = self.env['clio.media.work'].sudo().search_count([('work_type_id', 'in', types.ids)])
        return {
            'rated': len(rated),
            'group_left': len(queue.eligible(own_unrated, group_works)),
            'all_left': total - len(rated | skipped | self._wished(person, types)),
            'not_seen': len(skipped - rated),
        }

    @api.model
    def _catalogue(self, person, kind='book', offset=0, limit=25, genre_id=0):
        """(antal, id) för katalogen, det personen troligast har sett eller läst först.

        Obesvarade före besvarade. Bland dem: egna utan betyg, sådant minst
        MIN_READERS andra i smakgruppen har sett, därefter antal röster på TMDB.
        Gruppens antal används bara som ja/nej så att ingens läsning röjs.
        """
        self._check_person(person)
        types = self.env['clio.reco.engine'].sudo()._types(kind)
        own_unrated, own_known = self._own_state(person, kind, types)
        common = {g.work for g in self._group_works(person, kind, types, own_known)
                  if g.readers >= queue.MIN_READERS}
        rated, skipped = self._rated_and_skipped(person, kind, types)
        domain = [('work_type_id', 'in', types.ids)]
        if genre_id:
            domain.append(('genre_ids', 'child_of', genre_id))
        rows = self.env['clio.media.work'].sudo().search_read(
            domain, ['tmdb_votes', 'genre_ids'], order='name, id')
        never, avoid = self.env['clio.reco.engine']._disliked_genres(person)
        never, avoid = set(never.ids), set(avoid.ids)
        dislike = {r['id']: 2 if never & set(r['genre_ids']) else 1 if avoid & set(r['genre_ids']) else 0
                   for r in rows}
        answered, own = rated | skipped | self._wished(person, types), set(own_unrated)
        # Stabil sortering: i övrigt behålls titelordningen.
        rows.sort(key=lambda r: (r['id'] in answered, r['id'] not in own,
                                 dislike[r['id']], r['id'] not in common, -r['tmdb_votes']))
        ids = [r['id'] for r in rows]
        return len(ids), ids[offset:None if limit is None else offset + limit]

    @api.model
    def _genres(self, kind='book'):
        """Genrer som finns på något verk av typen."""
        types = self.env['clio.reco.engine'].sudo()._types(kind)
        return self.env['clio.media.genre'].sudo().search(
            [('id', 'in', self.env['clio.media.work'].sudo().search(
                [('work_type_id', 'in', types.ids)]).genre_ids.ids)], order='name')

    def _wished(self, person, types):
        return set(self.env['clio.reco.reading'].sudo().search(
            [('user_id', '=', person.id), ('work_type_id', 'in', types.ids),
             ('status', '=', 'to-read')]).work_id.ids)

    def _rated_and_skipped(self, person, kind, types):
        domain = [('user_id', '=', person.id)]
        skips = self.env['clio.reco.skip'].sudo().search(
            domain + [('work_id.work_type_id', 'in', types.ids)])
        return set(self._ratings(domain, kind, types).work_id.ids), set(skips.work_id.ids)

    def _own_state(self, person, kind, types):
        """(lästa utan betyg, senast först; alla verk personen redan har något på)."""
        domain = [('user_id', '=', person.id)]
        rated = set(self._ratings(domain, kind, types).work_id.ids)
        skipped = set(self.env['clio.reco.skip'].sudo().search(domain).work_id.ids)
        readings = self.env['clio.reco.reading'].sudo().search(
            domain + [('work_type_id', 'in', types.ids)])
        readings = readings.sorted(
            lambda r: (r.date_read or r.date_added or fields.Date.to_date('1900-01-01'), r.id),
            reverse=True)
        unrated = [r.work_id.id for r in readings
                   if r.status == 'read' and not r.is_hidden_signal
                   and r.work_id.id not in rated | skipped]
        return list(dict.fromkeys(unrated)), rated | skipped | set(readings.work_id.ids)

    def _group_works(self, person, kind, types, exclude):
        groups = self.env['clio.reco.group'].sudo().search([('member_ids', 'in', person.ids)])
        others = groups.member_ids.filtered(
            lambda u: u.active and not u.reco_is_machine and not u.reco_is_opted_out) - person
        if not others:
            return []
        never = self.env['clio.reco.engine']._disliked_genres(person)[0]
        if never:
            exclude = set(exclude) | set(self.env['clio.media.work'].sudo().search(
                [('genre_ids', 'in', never.ids)]).ids)
        domain = [('user_id', 'in', others.ids), ('work_id', 'not in', list(exclude))]
        readers, scores = {}, {}
        for rating in self._ratings(domain + [('consent', '!=', 'withdrawn')], kind, types):
            readers.setdefault(rating.work_id.id, set()).add(rating.user_id.id)
            scores.setdefault(rating.work_id.id, []).append(rating.score)
        not_read = {(s.user_id.id, s.work_id.id)
                    for s in self.env['clio.reco.skip'].sudo().search(domain)}
        for reading in self.env['clio.reco.reading'].sudo().search(
                domain + [('work_type_id', 'in', types.ids), ('status', '=', 'read')]):
            key = (reading.user_id.id, reading.work_id.id)
            if key not in not_read:
                readers.setdefault(key[1], set()).add(key[0])
        return [queue.GroupWork(w, len(users), tuple(sorted(scores.get(w, ()))))
                for w, users in readers.items()]

    def _ratings(self, domain, kind, types):
        context = self._context(kind)
        return self.env['clio.reco.rating'].sudo().search(
            domain + [('context_id', '=', context.id), ('work_id.work_type_id', 'in', types.ids)])

    def _context(self, kind):
        return self.env['clio.reco.engine'].sudo()._default_contexts(kind)

    # ------------------------------------------------------------ sökning

    @api.model
    def _search_works(self, term, kind='book', limit=SEARCH_LIMIT):
        """Id för verk vars titel eller upphov matchar."""
        term = (term or '').strip()
        if len(term) < MIN_SEARCH_LENGTH:
            return []
        types = self.env['clio.reco.engine'].sudo()._types(kind)
        return self.env['clio.media.work'].sudo().search(
            [('work_type_id', 'in', types.ids), '|', '|', ('name', 'ilike', term),
             ('author', 'ilike', term), ('title_en', 'ilike', term)], limit=limit).ids

    # ------------------------------------------------------------ svar

    @api.model
    def _answer(self, person, work, answer):
        """Spara ett svar: ett betyg (heltal), 'wish', 'not_read' eller 'unwanted'."""
        self._check_person(person)
        kind = self._kind_of(work)
        if answer == WISH:
            self._wish(person, work)
        elif answer in (NOT_READ, UNWANTED):
            self._not_read(person, work, kind, is_unwanted=answer == UNWANTED)
        elif type(answer) is int:
            self._rate(person, work, kind, answer)
        else:
            raise UserError('Okänt svar.')

    def _check_person(self, person):
        person.ensure_one()
        if person == self.env.user or self.env.su:
            return
        if not self.env.user.has_group('clio_reco.group_clio_reco_manager'):
            raise AccessError('Du kan bara svara för dig själv.')

    def _kind_of(self, work):
        work.ensure_one()
        code = work.sudo().work_type_id.code
        for kind, codes in WORK_TYPE_CODES.items():
            if code in codes:
                return kind
        raise UserError('Verket går inte att betygsätta här.')

    def _ratings_as(self, person):
        """Betygsmodellen att svara med. Anropa först efter _check_person.

        Ombud behöver sudo(): administratörer har ingen läs- eller skrivrätt till
        andras privata betyg, och ska inte få det utanför det här flödet.
        """
        Rating = self.env['clio.reco.rating']
        return Rating if person == self.env.user else Rating.sudo()

    def _own_rating(self, person, work, kind):
        return self._ratings_as(person).search([
            ('user_id', '=', person.id), ('work_id', '=', work.id),
            ('context_id', '=', self._context(kind).id)], limit=1)

    def _rate(self, person, work, kind, score):
        rating = self._own_rating(person, work, kind)
        if rating and person != self.env.user and rating.entered_by_id == person:
            raise UserError('Personen har själv satt det här betyget. Det kan bara hen ändra.')
        if rating:
            rating.write({'score': score, 'origin': 'manual'})
        else:
            self._ratings_as(person).create({
                'user_id': person.id, 'work_id': work.id,
                'context_id': self._context(kind).id, 'score': score})
        self._skips(person, work).unlink()
        # Den som sätter betyg har sett verket.
        self._not_seen(person, work).write({'status': 'read', 'is_hidden_signal': False})

    def _wish(self, person, work):
        Reading = self.env['clio.reco.reading']
        if not Reading.search_count([('user_id', '=', person.id), ('work_id', '=', work.id)]):
            Reading.create({
                'user_id': person.id, 'work_id': work.id, 'status': 'to-read',
                'date_added': fields.Date.context_today(Reading), 'source': 'manual'})
        self._skips(person, work).unlink()
        self._not_seen(person, work).write({'status': 'to-read'})

    def _not_read(self, person, work, kind, is_unwanted=False):
        if self._own_rating(person, work, kind):
            raise UserError('Det finns redan ett betyg på verket.')
        skip = self._skips(person, work)
        if not skip:
            skip = self.env['clio.reco.skip'].create({'user_id': person.id, 'work_id': work.id})
        skip.is_unwanted = is_unwanted
        # Läsningen behålls (annars skapar nästa import den igen) men är inte sedd.
        self.env['clio.reco.reading'].search([
            ('user_id', '=', person.id), ('work_id', '=', work.id),
            ('status', '=', 'read')]).write({'status': NOT_SEEN})

    def _not_seen(self, person, work):
        return self.env['clio.reco.reading'].search(
            [('user_id', '=', person.id), ('work_id', '=', work.id), ('status', '=', NOT_SEEN)])

    def _skips(self, person, work):
        return self.env['clio.reco.skip'].search(
            [('user_id', '=', person.id), ('work_id', '=', work.id)])
