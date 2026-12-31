import uuid
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged

from ..models import federation_harvest

SOURCE = str(uuid.uuid4())
EPOCH = str(uuid.uuid4())


class Source:
    """Låtsad källa: svarar på "sedan N" ur en lista av ändringar."""

    def __init__(self, database=SOURCE, epoch=EPOCH, page_size=2):
        self.database, self.epoch, self.page_size = database, epoch, page_size
        self.changes, self.calls, self.fail_after = [], [], None

    def rate(self, person, title, score=4, item=None, seq=None):
        item = item or str(uuid.uuid4())
        self._add({'id': item, 'deleted': False, 'person': person, 'score': score,
                   'scale': [1, 5],
                   'work': {'type': 'book', 'tmdb': False, 'isbn': [], 'titles': [title],
                            'author': 'Karin Exempel'}}, seq)
        return item

    def delete(self, item):
        self._add({'id': item, 'deleted': True})

    def _add(self, change, seq=None):
        last = self.changes[-1]['seq'] if self.changes else 0
        # Som hos en riktig källa: en rad ligger bara på sitt senaste nummer.
        self.changes = [old for old in self.changes if old['id'] != change['id']]
        self.changes.append(dict(change, seq=seq or last + 1))

    def __call__(self, harvest, peer, since):
        if self.fail_after is not None and len(self.calls) >= self.fail_after:
            raise federation_harvest.FetchError('avbrott')
        self.calls.append(since)
        later = [change for change in self.changes if change['seq'] > since]
        page = later[:self.page_size]
        return {'protocol': 1, 'database': self.database, 'epoch': self.epoch, 'changes': page,
                'next': page[-1]['seq'] if page else since, 'more': len(later) > len(page)}


@tagged('post_install', '-at_install', 'clio_reco_federation')
class TestFederationHarvest(TransactionCase):
    """Hämtning och lagring hos mottagaren. Påhittade verk och personer."""

    def setUp(self):
        super().setUp()
        self.Harvest = self.env['clio.reco.federation.harvest']
        self.Rating = self.env['clio.reco.federation.remote.rating']
        self.Person = self.env['clio.reco.federation.remote.person']
        self.peer = self.env['clio.reco.federation.peer'].create({
            'name': 'Källan', 'operator': 'Provbolaget', 'url': 'https://kalla.example.test',
            'remote_api_key': 'provnyckel'})
        self.works = self.env['clio.media.work'].create([
            {'name': f'Hämtbok {number}', 'author': 'Karin Exempel',
             'work_type_id': self.env.ref('clio_media.work_type_book').id}
            for number in range(5)])
        self.source = Source()
        self.first, self.second = str(uuid.uuid4()), str(uuid.uuid4())
        self.items = [self.source.rate(self.first, work.name) for work in self.works[:3]]

    def _fetch(self):
        with patch.object(type(self.Harvest), '_request_page',
                          lambda harvest, peer, since: self.source(harvest, peer, since)):
            self.Harvest._harvest_peer(self.peer)

    def _stored(self):
        return self.Rating.search([('peer_id', '=', self.peer.id)])

    def test_fetches_pages_and_matches(self):
        self._fetch()
        self.assertEqual(len(self._stored()), 3)
        self.assertEqual(self._stored().work_id, self.works[:3])
        self.assertEqual(self.peer.last_number, 3)
        self.assertEqual(self.source.calls, [0, 2])
        self.assertTrue(self.peer.last_contact)

    def test_same_change_twice(self):
        self._fetch()
        self.peer.last_number = 0
        self._fetch()
        self.assertEqual(len(self._stored()), 3)

    def test_interrupted_fetch_continues(self):
        self.source.fail_after = 1
        self._fetch()
        self.assertEqual((len(self._stored()), self.peer.last_number), (2, 2))
        self.assertEqual(self.peer.last_fetch_error, 'avbrott')
        self.source.fail_after = None
        self._fetch()
        self.assertEqual((len(self._stored()), self.peer.last_number), (3, 3))
        self.assertFalse(self.peer.last_fetch_error)

    def test_deletion_at_source(self):
        self._fetch()
        for item in self.items:
            self.source.delete(item)
        self._fetch()
        self.assertFalse(self._stored())
        self.assertFalse(self.Person.search([('peer_id', '=', self.peer.id)]))

    def test_new_epoch_reloads_everything(self):
        self._fetch()
        self.source = Source(epoch=str(uuid.uuid4()))
        self.source.rate(self.second, 'Hämtbok 4')
        self._fetch()
        self.assertEqual(self._stored().person_id.person_uid, self.second)
        self.assertEqual(len(self._stored()), 1)

    def test_unknown_protocol_is_rejected(self):
        with patch.object(type(self.Harvest), '_request_page',
                          lambda harvest, peer, since: {'protocol': 99}):
            self.Harvest._harvest_peer(self.peer)
        self.assertFalse(self._stored())
        self.assertIn('protokollversion', self.peer.last_fetch_error)

    def test_own_database_is_rejected(self):
        self.source.database = self.env['clio.reco.federation.identity']._database_uid()
        self._fetch()
        self.assertFalse(self._stored())

    def test_limit_stores_nothing(self):
        with patch.object(federation_harvest, 'MAX_RATINGS_PER_PEER', 1):
            self._fetch()
        self.assertFalse(self._stored())
        self.assertEqual(self.peer.last_number, 0)
        self.assertTrue(self.peer.last_fetch_error)

    def test_archived_peer_loses_its_data(self):
        self._fetch()
        self.peer.active = False
        self.assertFalse(self._stored())
        self.assertEqual(self.peer.last_number, 0)

    def test_new_address_loses_the_data(self):
        self._fetch()
        self.peer.url = 'https://ny.example.test'
        self.assertFalse(self._stored())

    def test_thirty_days_without_contact(self):
        self._fetch()
        self.peer.last_contact = fields.Datetime.now() - timedelta(days=29)
        self.Harvest._expire(self.peer)
        self.assertTrue(self._stored())
        self.peer.last_contact = fields.Datetime.now() - timedelta(days=31)
        self.Harvest._expire(self.peer)
        self.assertFalse(self._stored())

    def test_waiting_rating_is_matched_when_the_work_arrives(self):
        self.source.rate(self.second, 'Sen bok')
        self._fetch()
        waiting = self._stored().filtered(lambda rating: not rating.work_id)
        self.assertEqual(waiting.match_state, 'missing')
        work = self.works[0].copy({'name': 'Sen bok', 'author': 'Karin Exempel'})
        waiting._match()
        self.assertEqual((waiting.work_id, waiting.match_state), (work, 'found'))

    def test_identical_profiles_are_flagged(self):
        for work in self.works[3:]:
            self.source.rate(self.first, work.name)
        for work in self.works:
            self.source.rate(self.second, work.name)
        self._fetch()
        self.Person._flag_identical_profiles(5)
        flagged = self.Person.search([('has_identical_profile', '=', True)])
        self.assertEqual(flagged.mapped('person_uid'), [self.second])

    def test_identical_to_local_person(self):
        anna = new_test_user(self.env, login='anna@harvest.test', groups='base.group_portal')
        self.env['clio.reco.rating'].create([
            {'work_id': work.id, 'context_id': self.env.ref('clio_reco.context_bokbetyg').id,
             'user_id': anna.id, 'score': 4} for work in self.works])
        for work in self.works[3:]:
            self.source.rate(self.first, work.name)
        self._fetch()
        self.Person._flag_identical_profiles(5)
        self.assertTrue(self.Person.search([('person_uid', '=', self.first)]).has_identical_profile)

    def test_cron_runs(self):
        with patch.object(type(self.Harvest), '_request_page',
                          lambda harvest, peer, since: self.source(harvest, peer, since)):
            self.Harvest._run()
        self.assertEqual(len(self._stored()), 3)

    def test_what_is_published_can_be_fetched(self):
        """Utskickets svar går genom mottagarens kontroll och lagring."""
        anna = new_test_user(self.env, login='bo@harvest.test', groups='base.group_portal')
        self.env['clio.reco.rating'].create([
            {'work_id': work.id, 'context_id': self.env.ref('clio_reco.context_bokbetyg').id,
             'user_id': anna.id, 'score': 2} for work in self.works])
        receiver = self.env['clio.reco.federation.peer'].create(
            {'name': 'Mottagaren', 'operator': 'Provbolaget'})
        anna._reco_federation_set_sharing(True, receiver)
        Publication = self.env['clio.reco.federation.publication']
        Publication._publish()

        def answer(harvest, peer, since):
            changes, next_number, more = Publication._changes(receiver, since, 500)
            return {'protocol': 1, 'database': SOURCE, 'epoch': EPOCH, 'changes': changes,
                    'next': next_number, 'more': more}

        with patch.object(type(self.Harvest), '_request_page', answer):
            self.Harvest._harvest_peer(self.peer)
        self.assertEqual(self._stored().work_id, self.works)
        self.assertEqual(set(self._stored().mapped('score')), {2})

    def test_address_must_be_bare_https(self):
        for url in ('http://a.example.test', 'https://u:p@a.example.test',
                    'https://a.example.test/x?y=1'):
            with self.assertRaises(ValidationError):
                self.peer.url = url

    def test_request_refuses_redirect_and_sends_key_in_header(self):
        class Redirect:
            status_code = 302

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        with patch.object(federation_harvest.requests, 'get', return_value=Redirect()) as get:
            self.Harvest._harvest_peer(self.peer)
        self.assertFalse(get.call_args.kwargs['allow_redirects'])
        self.assertEqual(get.call_args.kwargs['headers']['Authorization'], 'Bearer provnyckel')
        self.assertNotIn('provnyckel', get.call_args.args[0])
        self.assertIn('302', self.peer.last_fetch_error)

    def test_request_reads_a_normal_answer(self):
        class Answer:
            status_code = 200

            def __init__(self, body):
                self.body = body

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def iter_content(self, size):
                yield self.body[:3]
                yield self.body[3:]

        def request(body):
            with patch.object(federation_harvest.requests, 'get', return_value=Answer(body)):
                return self.Harvest._request_page(self.peer, 0)

        self.assertEqual(request(b'{"protocol": 1}'), {'protocol': 1})
        with self.assertRaises(federation_harvest.FetchError):
            request(b'<html>')
        with patch.object(federation_harvest, 'MAX_RESPONSE_BYTES', 4):
            with self.assertRaises(federation_harvest.FetchError):
                request(b'{"protocol": 1}')

    def test_manager_cannot_change_address_or_fetch(self):
        manager = new_test_user(
            self.env, login='chef@harvest.test',
            groups='base.group_user,clio_reco.group_clio_reco_manager')
        peer = self.peer.with_user(manager)
        with self.assertRaises(AccessError):
            peer.write({'url': 'https://annan.example.test'})
        with self.assertRaises(AccessError):
            peer.action_fetch_now()
