from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install', 'clio_reco')
class TestRecoQueue(TransactionCase):
    """Anna (portal), två familjemedlemmar, en kurator, en administratör och en bot."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env

        def user(login, group='base.group_portal', **extra):
            return new_test_user(env, login=f'{login}@queue.test', groups=group, **extra)

        cls.anna = user('anna')
        cls.bo = user('bo')
        cls.cia = user('cia')
        cls.curator = user('curator', 'base.group_user,clio_reco.group_clio_reco_curator')
        cls.boss = user('boss', 'base.group_user,clio_reco.group_clio_reco_manager')
        cls.bot = user('bot')
        cls.bot.reco_is_machine = True
        env['clio.reco.group'].create({
            'name': 'Köfamilj',
            'member_ids': [(6, 0, (cls.anna | cls.bo | cls.cia | cls.bot).ids)]})
        cls.ctx = env.ref('clio_reco.context_bokbetyg')
        book = env.ref('clio_media.work_type_book')
        cls.own, cls.common, cls.lonely, cls.machine = env['clio.media.work'].create(
            [{'name': f'Köbok {n}', 'work_type_id': book.id}
             for n in ('egen', 'vanlig', 'ensam', 'maskin')])
        cls._read(cls.anna, cls.own)
        for reader, work in ((cls.bo, cls.common), (cls.cia, cls.common), (cls.bo, cls.lonely),
                             (cls.bo, cls.machine), (cls.bot, cls.machine)):
            cls._read(reader, work)

    @classmethod
    def _read(cls, user, work):
        return cls.env['clio.reco.reading'].create(
            {'user_id': user.id, 'work_id': work.id, 'status': 'read'})

    def _queue(self, user, person=None, **kw):
        return [row['work_id'] for row in
                self.env['clio.reco.queue'].with_user(user)._queue(person or user, **kw)]

    def _answer(self, user, work, answer, person=None):
        self.env['clio.reco.queue'].with_user(user)._answer(person or user, work, answer)

    def _rating(self, person, work):
        return self.env['clio.reco.rating'].search(
            [('user_id', '=', person.id), ('work_id', '=', work.id)])

    def _imported(self, person, work, score):
        return self.env['clio.reco.rating'].create({
            'user_id': person.id, 'work_id': work.id, 'context_id': self.ctx.id,
            'score': score, 'origin': 'import'})

    def test_queue_own_reads_first_then_common_without_single_readers_or_machines(self):
        self.assertEqual(self._queue(self.anna), [self.own.id, self.common.id])

    def test_without_taste_group_only_own_reads(self):
        loner = new_test_user(self.env, login='loner@queue.test', groups='base.group_portal')
        self._read(loner, self.own)
        self.assertEqual(self._queue(loner), [self.own.id])

    def test_portal_rating_is_manual_and_entered_by_self(self):
        self._answer(self.anna, self.own, 4)
        rating = self._rating(self.anna, self.own)
        self.assertEqual((rating.score, rating.origin, rating.entered_by_id),
                         (4, 'manual', self.anna))
        self.assertEqual((rating.visibility, rating.consent), ('private', 'unset'))
        self.assertNotIn(self.own.id, self._queue(self.anna))

    def test_same_score_on_import_becomes_manual_and_import_leaves_it(self):
        self._imported(self.anna, self.own, 3)
        self.assertEqual(self._rating(self.anna, self.own).entered_by_id, self.env.user)
        self._answer(self.anna, self.own, 3)
        self.assertEqual(self._rating(self.anna, self.own).origin, 'manual')
        written = self.env['clio.reco.import']._write_rating(
            self.anna, self.own, {'rating': 1, 'source': 'goodreads'})
        self.assertEqual((written, self._rating(self.anna, self.own).score), (0, 3))

    def test_origin_and_entered_by_cannot_be_forged(self):
        rating = self.env['clio.reco.rating'].with_user(self.anna).with_context(
            default_origin='import').create({
                'work_id': self.own.id, 'context_id': self.ctx.id, 'score': 2,
                'origin': 'import', 'entered_by_id': self.bo.id})
        rating.with_user(self.anna).write({'origin': 'ai', 'entered_by_id': self.bo.id})
        self.assertEqual((rating.origin, rating.entered_by_id), ('manual', self.anna))

    def test_only_manager_answers_for_someone_else(self):
        for user in (self.bo, self.curator):
            with self.assertRaises(AccessError):
                self._answer(user, self.own, 4, person=self.anna)
            with self.assertRaises(AccessError):
                self._queue(user, person=self.anna)
        self._answer(self.boss, self.own, 4, person=self.anna)
        rating = self._rating(self.anna, self.own)
        self.assertEqual((rating.user_id, rating.entered_by_id), (self.anna, self.boss))
        self._answer(self.boss, self.own, 5, person=self.anna)
        self.assertEqual(rating.score, 5)

    def test_proxy_on_imported_rating_becomes_manual_without_wider_access(self):
        rating = self._imported(self.anna, self.own, 3)
        self._answer(self.boss, self.own, 3, person=self.anna)
        self.assertEqual((rating.origin, rating.entered_by_id), ('manual', self.boss))
        self.assertFalse(self.env['clio.reco.rating'].with_user(self.boss).search(
            [('user_id', '=', self.anna.id)]))

    def test_proxy_cannot_change_own_answer(self):
        self._answer(self.anna, self.own, 2)
        with self.assertRaises(UserError):
            self._answer(self.boss, self.own, 5, person=self.anna)
        self.assertEqual(self._rating(self.anna, self.own).score, 2)

    def test_wish_creates_to_read(self):
        self._answer(self.anna, self.common, 'wish')
        reading = self.env['clio.reco.reading'].search(
            [('user_id', '=', self.anna.id), ('work_id', '=', self.common.id)])
        self.assertEqual(reading.status, 'to-read')
        self.assertNotIn(self.common.id, self._queue(self.anna))

    def test_not_read_hides_signal_and_survives_import(self):
        self._answer(self.anna, self.own, 'not_read')
        self.assertNotIn(self.own.id, self._queue(self.anna))
        self.env['clio.reco.person.map'].create({'user_id': self.anna.id, 'label': 'KöAnna'})
        self.env['clio.reco.import'].import_entries([{
            'person': 'KöAnna', 'title': 'Köbok egen', 'author': '', 'status': 'read',
            'rating': None, 'date_read': None, 'date_added': None, 'source': 'goodreads'}])
        reading = self.env['clio.reco.reading'].search(
            [('user_id', '=', self.anna.id), ('work_id', '=', self.own.id)])
        self.assertEqual((reading.status, reading.is_read), ('not_seen', False))
        engine = self.env['clio.reco.engine']
        read_by, _wished = engine._group_reading_state(
            self.anna, engine._types('book'), {})
        self.assertNotIn(self.own.id, read_by)

    def test_rating_clears_not_read(self):
        self._answer(self.anna, self.common, 'not_read')
        self._answer(self.anna, self.common, 4)
        self.assertFalse(self.env['clio.reco.skip'].search([('user_id', '=', self.anna.id)]))
        with self.assertRaises(UserError):
            self._answer(self.anna, self.common, 'not_read')

    def test_not_read_status_and_way_back(self):
        Reading = self.env['clio.reco.reading']
        own = [('user_id', '=', self.anna.id), ('work_id', '=', self.own.id)]
        skips = self.env['clio.reco.skip']
        self._answer(self.anna, self.own, 'not_read')
        self.assertEqual(Reading.search(own).status, 'not_seen')
        # En ny läsning från en import blir inte heller sedd.
        later = Reading.create({'user_id': self.anna.id, 'work_id': self.own.id,
                                'date_read': '2025-03-01', 'source': 'netflix'})
        self.assertEqual(later.status, 'not_seen')
        later.unlink()
        self._answer(self.anna, self.own, 4)
        self.assertEqual(Reading.search(own).status, 'read')
        self.assertFalse(skips.search(own))

    def test_manual_change_to_read_removes_not_read(self):
        own = [('user_id', '=', self.anna.id), ('work_id', '=', self.own.id)]
        self._answer(self.anna, self.own, 'not_read')
        reading = self.env['clio.reco.reading'].search(own)
        reading.with_user(self.anna).write({'status': 'read'})
        self.assertEqual(reading.status, 'read')
        self.assertFalse(self.env['clio.reco.skip'].search(own))

    def test_unwanted_is_marked_and_can_be_changed(self):
        skips = self.env['clio.reco.skip']
        domain = [('user_id', '=', self.anna.id), ('work_id', '=', self.common.id)]
        self._answer(self.anna, self.common, 'unwanted')
        self.assertTrue(skips.search(domain).is_unwanted)
        self.assertNotIn(self.common.id, self._queue(self.anna))
        self._answer(self.anna, self.common, 'not_read')
        self.assertFalse(skips.search(domain).is_unwanted)
        self._answer(self.anna, self.common, 'wish')
        self.assertFalse(skips.search(domain))

    def test_invalid_answer_is_rejected(self):
        for answer in ('5', None, True):
            with self.assertRaises(UserError):
                self._answer(self.anna, self.own, answer)

    def test_search_matches_title(self):
        queue = self.env['clio.reco.queue'].with_user(self.anna)
        self.assertEqual(queue._search_works('Köbok vanlig'), [self.common.id])
        self.assertEqual(queue._search_works('K'), [])
