import uuid

from odoo.tests import TransactionCase, new_test_user, tagged

from ..models import federation_matcher as matcher


@tagged('post_install', '-at_install', 'clio_reco_federation')
class TestFederationEngine(TransactionCase):
    """Fjärrtvillingar i motorn. Påhittade verk och personer."""

    def setUp(self):
        super().setUp()
        self.env['ir.config_parameter'].set_param('clio_reco.min_overlap', '3')
        self.env['ir.config_parameter'].set_param('clio_reco.min_twin_likes', '1')
        self.Engine = self.env['clio.reco.engine']
        self.book = self.env.ref('clio_media.work_type_book')
        self.peer = self.env['clio.reco.federation.peer'].create(
            {'name': 'Källan', 'operator': 'Provbolaget'})
        self.common = self._works('Gemensam', 4)
        self.tip = self._works('Tips', 1)
        self.anna = new_test_user(self.env, 'fed_anna', groups='base.group_portal')
        self.anna._reco_federation_set_sharing(True, self.peer)
        for work, score in zip(self.common, (5, 4, 2, 1)):
            self._rate(self.anna, work, score)
        self.twin = self._remote_person(dict(zip(self.common + self.tip, (5, 4, 2, 1, 5))))

    def _works(self, prefix, count):
        return self.env['clio.media.work'].create([
            {'name': f'{prefix} {number}', 'author': 'Karin Exempel',
             'work_type_id': self.book.id} for number in range(count)])

    def _rate(self, user, work, score):
        self.env['clio.reco.rating'].create({
            'user_id': user.id, 'work_id': work.id, 'score': score,
            'context_id': self.env.ref('clio_reco.context_bokbetyg').id})

    def _remote_person(self, scores, uid=None, peer=None):
        peer = peer or self.peer
        person = self.env['clio.reco.federation.remote.person'].create(
            {'peer_id': peer.id, 'person_uid': uid or str(uuid.uuid4())})
        self.env['clio.reco.federation.remote.rating'].create([
            {'peer_id': peer.id, 'person_id': person.id, 'item_uid': str(uuid.uuid4()),
             'work_id': work.id, 'match_state': matcher.FOUND, 'score': score,
             'scale_min': 1, 'scale_max': 5} for work, score in scores.items()])
        return person

    def _recommend(self, **context):
        return self.Engine.with_user(self.anna).with_context(**context).recommend(self.anna)

    def _ids(self, result):
        return [rec['work_id'] for rec in result['recommendations']]

    def test_remote_twin_gives_anonymous_recommendation(self):
        result = self._recommend()
        self.assertEqual(self._ids(result), self.tip.ids)
        self.assertEqual([twin['name'] for twin in result['twins']], [False])
        self.assertEqual(result['recommendations'][0]['twin_names'], [])

    def test_single_remote_rating_is_not_shown(self):
        rec = self._recommend()['recommendations'][0]
        self.assertFalse(rec['twin_avg'])

    def test_two_remote_raters_give_an_average(self):
        self._remote_person(dict(zip(self.common + self.tip, (5, 4, 2, 1, 4))))
        rec = self._recommend()['recommendations'][0]
        self.assertEqual(rec['twin_avg'], 4.5)

    def test_nothing_without_own_yes(self):
        self.anna._reco_federation_set_sharing(False)
        result = self._recommend()
        self.assertEqual(result['recommendations'], [])
        self.assertEqual(result['stats']['comparable'], 0)

    def test_only_sources_the_person_shares_with(self):
        other = self.env['clio.reco.federation.peer'].create(
            {'name': 'Ny källa', 'operator': 'Annan'})
        self._remote_person({work: 3 for work in self.common}, peer=other)
        self.assertEqual(self._recommend()['stats']['comparable'], 1)

    def test_own_copy_elsewhere_is_not_a_twin(self):
        self.twin.person_uid = self.anna.sudo().reco_federation_uid
        self.assertEqual(self._recommend()['twins'], [])

    def test_identical_profile_is_left_out(self):
        self.twin.has_identical_profile = True
        self.assertEqual(self._recommend()['twins'], [])

    def test_same_person_at_two_sources_counts_once(self):
        other = self.env['clio.reco.federation.peer'].create(
            {'name': 'Andra källan', 'operator': 'Annan'})
        self.anna._reco_federation_set_sharing(True, self.peer | other)
        self._remote_person({work: 4 for work in self.tip}, uid=self.twin.person_uid, peer=other)
        self.assertEqual(self._recommend()['stats']['comparable'], 1)

    def test_hidden_test_uses_remote_ratings(self):
        work = self.common[0]
        engine = self.Engine.with_user(self.anna)
        with_remote = engine.hidden_test([work.id])[0]
        without = engine.with_context(reco_without_federation=True).hidden_test([work.id])[0]
        self.assertEqual(with_remote['position'], 1)
        self.assertFalse(without['position'])

    def test_measure_compares_with_and_without(self):
        result = self.Engine._federation_measure('book')
        self.assertEqual(result['persons'], 1)
        self.assertEqual(result['without']['twins'], 0)
        self.assertEqual(result['with']['twins'], 1)
