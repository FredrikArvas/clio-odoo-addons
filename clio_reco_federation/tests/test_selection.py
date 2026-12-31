from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install', 'clio_reco_federation')
class TestFederationSelection(TransactionCase):
    """Ett test per villkor för att ett betyg får skickas. Påhittade verk och personer."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.anna = new_test_user(env, login='anna@selection.test', groups='base.group_portal')
        cls.peer = env['clio.reco.federation.peer'].create(
            {'name': 'Provrådgivaren', 'operator': 'Provbolaget'})
        cls.context = env.ref('clio_reco.context_bokbetyg')
        cls.works = env['clio.media.work'].create([
            {'name': f'Urvalsbok {number}', 'author': 'Karin Exempel',
             'work_type_id': env.ref('clio_media.work_type_book').id}
            for number in range(5)])
        cls.ratings = env['clio.reco.rating'].create([
            {'work_id': work.id, 'context_id': cls.context.id, 'user_id': cls.anna.id,
             'score': 4, 'comment': 'hemlig kommentar'}
            for work in cls.works])
        cls.anna._reco_federation_set_sharing(True, cls.peer)

    def _shared(self):
        return self.env['clio.reco.federation.selection']._shareable_ratings(self.anna)

    def test_all_conditions_met(self):
        self.assertEqual(self._shared(), self.ratings)

    def test_payload_holds_nothing_else(self):
        payload = self.env['clio.reco.federation.selection']._payload(self.ratings[0])
        self.assertEqual(set(payload), {'person', 'work', 'score', 'scale'})
        self.assertEqual(set(payload['work']), {'type', 'tmdb', 'isbn', 'titles', 'author'})
        self.assertEqual(payload['person'], self.anna.reco_federation_uid)
        self.assertNotIn('hemlig', str(payload))
        self.assertNotIn('anna@', str(payload))

    def test_no_consent(self):
        bo = new_test_user(self.env, login='bo@selection.test', groups='base.group_portal')
        self.assertFalse(bo.reco_federation_is_sharing)
        self.assertFalse(bo._reco_federation_recipients())

    def test_withdrawn_consent(self):
        self.anna._reco_federation_set_sharing(False)
        self.assertFalse(self._shared())
        self.assertFalse(self.anna.reco_federation_peer_ids)

    def test_old_text_version(self):
        self.anna.sudo().reco_federation_text_version = '0'
        self.assertFalse(self._shared())

    def test_opted_out(self):
        self.anna.reco_is_opted_out = True
        self.assertFalse(self._shared())

    def test_machine_account(self):
        self.anna.reco_is_machine = True
        self.assertFalse(self._shared())

    def test_new_peer_is_not_covered_by_old_consent(self):
        self.env['clio.reco.federation.peer'].create({'name': 'Ny', 'operator': 'Annan'})
        self.assertEqual(self.anna._reco_federation_recipients(), self.peer)

    def test_archived_peer(self):
        self.peer.active = False
        self.assertFalse(self._shared())

    def test_sensitive_context(self):
        self.context.is_sensitive = True
        self.assertFalse(self._shared())

    def test_other_context_does_not_count(self):
        other = self.env['clio.reco.context'].create({'name': 'Annat', 'state': 'approved'})
        self.ratings[0].context_id = other
        self.assertFalse(self._shared(), 'fyra delbara räcker inte')

    def test_ai_rating_does_not_count(self):
        self.ratings[0].sudo().write({'origin': 'ai'})
        self.assertFalse(self._shared(), 'fyra delbara räcker inte')

    def test_rating_with_withdrawn_consent_does_not_count(self):
        self.ratings[0].consent = 'withdrawn'
        self.assertFalse(self._shared())

    def test_import_counts(self):
        self.ratings.sudo().write({'origin': 'import'})
        self.assertEqual(self._shared(), self.ratings)
