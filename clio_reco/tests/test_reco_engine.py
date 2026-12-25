from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install', 'clio_reco')
class TestRecoEngine(TransactionCase):
    """Syntetiska profiler med känt facit.

    Gruppen P = {anna}. I familjen finns tvillingen tora (samma smak) och
    motpolen mats (omvänd smak). Ute (ej gruppmedlem, inget samtycke) och
    maskinkontot har betyg men får aldrig påverka.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        env['ir.config_parameter'].sudo().set_param('clio_reco.min_overlap', '3')
        env['ir.config_parameter'].sudo().set_param('clio_reco.min_twin_likes', '1')
        cls.ctx = env.ref('clio_reco.context_bokbetyg')
        book = env.ref('clio_media.work_type_book')
        cls.crime = env['clio.media.genre'].create({'name': 'Testdeckare'})
        cls.drama = env['clio.media.genre'].create({'name': 'Testdrama'})
        portal = env.ref('base.group_portal')
        cls.curator_group = env.ref('clio_reco.group_clio_reco_curator')

        def user(name, groups=portal, **extra):
            return env['res.users'].create(dict(
                {'name': name, 'login': f'{name}@engine.test', 'group_ids': [(6, 0, groups.ids)]},
                **extra))

        cls.anna = user('anna', cls.curator_group)
        cls.tora = user('tora')
        cls.mats = user('mats')
        cls.ute = user('ute')
        cls.bot = user('bot', reco_is_machine=True)
        cls.family = env['clio.reco.group'].create({
            'name': 'Testfamilj', 'member_ids': [(6, 0, (cls.anna | cls.tora | cls.mats | cls.bot).ids)]})

        def work(name, genre=None):
            return env['clio.media.work'].create({
                'name': name, 'work_type_id': book.id,
                'genre_ids': [(6, 0, genre.ids)] if genre else []})

        cls.shared = [work(f'Gemensam {i}') for i in range(5)]
        cls.tip_crime = work('Tvillingens deckare', cls.crime)
        cls.tip_drama = work('Tvillingens drama', cls.drama)
        cls.mats_tip = work('Motpolens favorit', cls.crime)
        cls.ute_tip = work('Utomståendes favorit', cls.crime)
        cls.bot_tip = work('Maskinens favorit', cls.crime)
        cls.read_by_anna = work('Redan läst av Anna', cls.crime)

        taste = [5, 5, 1, 2, 4]
        cls._rate(cls.anna, cls.shared, taste)
        cls._rate(cls.tora, cls.shared, taste)
        cls._rate(cls.mats, cls.shared, [6 - s for s in taste])
        cls._rate(cls.ute, cls.shared, taste)
        cls._rate(cls.bot, cls.shared, taste)
        cls._rate(cls.tora, [cls.tip_crime, cls.tip_drama, cls.read_by_anna], [5, 4, 5])
        cls._rate(cls.mats, [cls.mats_tip, cls.tip_crime], [5, 1])
        cls._rate(cls.ute, [cls.ute_tip], [5])
        cls._rate(cls.bot, [cls.bot_tip], [5])
        env['clio.reco.reading'].create({
            'user_id': cls.anna.id, 'work_id': cls.read_by_anna.id, 'status': 'read'})

    @classmethod
    def _rate(cls, user, works, scores):
        cls.env['clio.reco.rating'].create([{
            'work_id': w.id, 'context_id': cls.ctx.id, 'user_id': user.id, 'score': s,
            'origin': 'import'} for w, s in zip(works, scores)])

    def _ids(self, result):
        return [r['work_id'] for r in result['recommendations']]

    def test_twin_favourites_ranked_outsiders_and_machines_ignored(self):
        result = self.env['clio.reco.engine'].recommend(self.anna)
        ids = self._ids(result)
        self.assertEqual(ids[:2], [self.tip_crime.id, self.tip_drama.id])
        for excluded in (self.mats_tip, self.ute_tip, self.bot_tip, self.read_by_anna):
            self.assertNotIn(excluded.id, ids)
        self.assertEqual(result['stats']['twins'], 1)
        self.assertEqual(result['stats']['comparable'], 2)  # tora + mats, inte bot/ute

    def test_unread_toggle_allows_work_read_by_one(self):
        ids = self._ids(self.env['clio.reco.engine'].recommend(self.anna, unread_mode='few', max_readers=1))
        self.assertIn(self.read_by_anna.id, ids)

    def test_genre_filter(self):
        ids = self._ids(self.env['clio.reco.engine'].recommend(self.anna, genres=self.drama))
        self.assertEqual(ids, [self.tip_drama.id])

    def test_twin_name_hidden_unless_allowed(self):
        result = self.env['clio.reco.engine'].recommend(self.anna)
        self.assertFalse(result['twins'][0]['name'])
        self.assertEqual(result['recommendations'][0]['twin_names'], [])
        self.tora.reco_show_as_twin = True
        result = self.env['clio.reco.engine'].recommend(self.anna)
        self.assertEqual(result['twins'][0]['name'], 'tora')

    def test_consent_makes_outsider_comparable(self):
        self.env['clio.reco.rating'].search([('user_id', '=', self.ute.id)]).write({'consent': 'given'})
        result = self.env['clio.reco.engine'].recommend(self.anna)
        self.assertIn(self.ute_tip.id, self._ids(result))

    def test_curator_cannot_compare_with_non_member(self):
        engine = self.env['clio.reco.engine'].with_user(self.anna)
        with self.assertRaises(AccessError):
            engine.recommend(self.ute)
        self.assertTrue(engine.recommend(self.anna)['recommendations'])

    def test_sensitive_context_rejected(self):
        sensitive = self.env.ref('clio_reco.context_passar_begravning')
        with self.assertRaises(UserError):
            self.env['clio.reco.engine'].recommend(self.anna, contexts=sensitive)

    def test_no_persons_rejected(self):
        with self.assertRaises(UserError):
            self.env['clio.reco.engine'].recommend(self.env['res.users'])

    def test_implicit_reading_counts_as_weak_like(self):
        work = self.env['clio.media.work'].create({
            'name': 'Bara läst av tvillingen',
            'work_type_id': self.env.ref('clio_media.work_type_book').id})
        self.env['clio.reco.reading'].create({'user_id': self.tora.id, 'work_id': work.id, 'status': 'read'})
        ids = self._ids(self.env['clio.reco.engine'].recommend(self.anna))
        self.assertIn(work.id, ids)
        self.assertLess(ids.index(work.id), len(ids))

    def test_wizard_with_template_motivation_and_no_llm_call(self):
        wizard = self.env['clio.reco.advisor'].create({
            'person_ids': [(6, 0, self.anna.ids)], 'use_llm': False})
        with patch('odoo.addons.clio_reco.wizard.reco_advisor.requests.post') as post:
            wizard.action_run()
        post.assert_not_called()
        self.assertEqual(wizard.state, 'done')
        self.assertEqual(wizard.line_ids[0].work_id, self.tip_crime)
        self.assertIn('smaktvilling', wizard.line_ids[0].motivation)
        self.assertEqual(wizard.motivation_source, 'mall')
        action = wizard.action_export_html()
        self.assertIn('/web/content/', action['url'])

    def test_wizard_llm_sends_no_names_and_uses_answer(self):
        self.tora.reco_show_as_twin = True
        wizard = self.env['clio.reco.advisor'].create({'person_ids': [(6, 0, self.anna.ids)]})
        work_id = self.tip_crime.id

        class FakeResponse:
            status_code = 200

            def raise_for_status(self):
                return None

            def json(self):
                return {'content': [{'type': 'text', 'text':
                        '{"motiveringar": [{"id": %d, "text": "AI-text"}]}' % work_id}],
                        'usage': {'input_tokens': 1, 'output_tokens': 1}}

        with patch.dict('os.environ', {'ANTHROPIC_API_KEY': 'test-key'}), \
                patch('odoo.addons.clio_reco.wizard.reco_advisor.requests.post',
                      return_value=FakeResponse()) as post:
            wizard.action_run()
        payload = str(post.call_args.kwargs['json'])
        for name in ('anna', 'tora', 'mats'):
            self.assertNotIn(name, payload)
        self.assertEqual(wizard.line_ids[0].motivation, 'AI-text')
        self.assertTrue(wizard.motivation_source.startswith('AI'))

    def test_wizard_without_api_key_falls_back(self):
        wizard = self.env['clio.reco.advisor'].create({'person_ids': [(6, 0, self.anna.ids)]})
        with patch.dict('os.environ', {}, clear=True), \
                patch('odoo.addons.clio_reco.wizard.reco_advisor.requests.post') as post:
            wizard.action_run()
        post.assert_not_called()
        self.assertIn('mall', wizard.motivation_source)

    # ------------------------------------------------------------ gömt-bok-test

    def test_hidden_work_found_again(self):
        engine = self.env['clio.reco.engine'].with_user(self.anna)
        self._rate(self.anna, [self.tip_crime], [5])
        self.assertIn(self.tip_crime.id, engine.liked_work_ids())
        result = engine.hidden_test([self.tip_crime.id])[0]
        self.assertEqual(result['position'], 1)
        self.assertEqual(result['popularity_position'], 3)  # motpolens och dramat går före
        self.assertIsNone(result['miss_reason'])
        # testet ändrar inget: betyget finns kvar och verket föreslås inte i vanlig körning
        self.assertNotIn(self.tip_crime.id, self._ids(engine.recommend(self.anna)))

    def test_hidden_work_nobody_else_read_is_explained(self):
        work = self.env['clio.media.work'].create({
            'name': 'Bara Annas', 'work_type_id': self.env.ref('clio_media.work_type_book').id})
        self._rate(self.anna, [work], [5])
        result = self.env['clio.reco.engine'].with_user(self.anna).hidden_test([work.id])[0]
        self.assertIsNone(result['position'])
        self.assertEqual(result['miss_reason'], 'unread_by_twins')

    def test_hidden_test_rejects_work_not_liked_by_user(self):
        engine = self.env['clio.reco.engine'].with_user(self.anna)
        with self.assertRaises(UserError):
            engine.hidden_test([self.tip_crime.id])  # tora har läst den, inte anna

    def test_hidden_test_wizard(self):
        Wizard = self.env['clio.reco.hidden.test'].with_user(self.anna)
        wizard = Wizard.create({})
        self.assertIn(self.read_by_anna, wizard.allowed_work_ids)
        with self.assertRaises(UserError):
            wizard.action_test_one()
        wizard.work_id = self.read_by_anna
        wizard.action_test_one()
        self.assertEqual(wizard.state, 'done')
        self.assertTrue(wizard.line_ids.is_top)
        self.assertIn('1 av 1', wizard.summary)
        wizard.action_back()
        wizard.action_test_all()
        self.assertEqual(len(wizard.line_ids), len(wizard.allowed_work_ids))

