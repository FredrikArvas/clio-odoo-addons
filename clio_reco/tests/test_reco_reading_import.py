from psycopg2 import IntegrityError

from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger


@tagged('post_install', '-at_install', 'clio_reco')
class TestRecoReadingImport(TransactionCase):
    """Läsningar, personmappning, importens idempotens och granskningskön."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.type_book = env.ref('clio_media.work_type_book')
        cls.ctx_book = env.ref('clio_reco.context_bokbetyg')
        portal = env.ref('base.group_portal')
        cls.user_a = env['res.users'].create({
            'name': 'Läsare A', 'login': 'reader_a@test.local', 'group_ids': [(6, 0, [portal.id])]})
        cls.user_b = env['res.users'].create({
            'name': 'Läsare B', 'login': 'reader_b@test.local', 'group_ids': [(6, 0, [portal.id])]})
        env['clio.reco.person.map'].create([
            {'user_id': cls.user_a.id, 'label': 'TestA'},
            {'user_id': cls.user_b.id, 'label': 'TestB'},
        ])
        cls.importer = env['clio.reco.import']
        cls.works = [
            {'title': 'Testboken om allt', 'author': 'Erik Ek', 'isbn': '978-91-0-000000-1',
             'genres': ['Deckare'], 'year': 2001},
            {'title': 'Systrarna', 'author': 'Anna Andersson', 'genres': ['Romance']},
            {'title': 'Ett tredje verk', 'author': 'Bo Berg', 'genres': []},
        ]

    def _entry(self, **vals):
        entry = {'person': 'TestA', 'title': 'Testboken om allt', 'author': 'Ek, Erik',
                 'rating': 4, 'status': 'read', 'date_read': None,
                 'date_added': '2024-01-02', 'source': 'goodreads'}
        entry.update(vals)
        return entry

    # ------------------------------------------------------------ läsning

    def test_reading_unique_per_date_but_rereading_allowed(self):
        work = self.env['clio.media.work'].create({'name': 'Omläsning', 'work_type_id': self.type_book.id})
        reading = self.env['clio.reco.reading']
        reading.create({'user_id': self.user_a.id, 'work_id': work.id, 'date_read': '2020-01-01'})
        reading.create({'user_id': self.user_a.id, 'work_id': work.id, 'date_read': '2023-05-05'})
        reading.create({'user_id': self.user_a.id, 'work_id': work.id})
        with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'):
            with self.env.cr.savepoint():
                reading.create({'user_id': self.user_a.id, 'work_id': work.id})
        self.assertEqual(work.reading_count, 3)

    def test_is_read_follows_status(self):
        work = self.env['clio.media.work'].create({'name': 'Status', 'work_type_id': self.type_book.id})
        rec = self.env['clio.reco.reading'].create(
            {'user_id': self.user_a.id, 'work_id': work.id, 'status': 'to-read'})
        self.assertFalse(rec.is_read)
        rec.status = 'dnf'
        self.assertTrue(rec.is_read)

    # ------------------------------------------------------------ verk

    def test_import_works_is_idempotent_and_dry_run_writes_nothing(self):
        count = self.env['clio.media.work'].search_count([])
        dry = self.importer.import_works(self.works, dry_run=True)
        self.assertEqual(dry['created'], 3)
        self.assertEqual(self.env['clio.media.work'].search_count([]), count)
        first = self.importer.import_works(self.works)
        second = self.importer.import_works(self.works)
        self.assertEqual(first['created'], 3)
        self.assertEqual(second['created'], 0)
        self.assertEqual(second['existing'], 3)
        work = self.importer._find_by_isbn('9789100000001')
        self.assertEqual(work.name, 'Testboken om allt')
        self.assertEqual(work.genre_ids.mapped('name'), ['Deckare'])

    def test_existing_work_is_never_modified(self):
        work = self.env['clio.media.work'].create({
            'name': 'Systrarna', 'author': 'Anna Andersson', 'work_type_id': self.type_book.id,
            'description': '<p>Original</p>'})
        self.importer.import_works([{'title': 'Systrarna', 'author': 'Anna Andersson',
                                     'description': 'Ny text', 'genres': ['Romance']}])
        self.assertIn('Original', work.description)
        self.assertFalse(work.genre_ids)

    # ------------------------------------------------------------ läsningar/betyg

    def test_import_entries_creates_reading_and_rating_idempotently(self):
        self.importer.import_works(self.works)
        stats = self.importer.import_entries([self._entry()])
        self.assertEqual((stats['matched'], stats['ratings'], stats['readings']), (1, 1, 1))
        self.importer.import_entries([self._entry(rating=5)])
        ratings = self.env['clio.reco.rating'].search([('user_id', '=', self.user_a.id)])
        readings = self.env['clio.reco.reading'].search([('user_id', '=', self.user_a.id)])
        self.assertEqual(len(ratings), 1)
        self.assertEqual(ratings.score, 5)
        self.assertEqual((ratings.origin, ratings.source, ratings.context_id), ('import', 'goodreads', self.ctx_book))
        self.assertEqual(len(readings), 1)

    def _readings_a(self):
        return self.env['clio.reco.reading'].search([('user_id', '=', self.user_a.id)])

    def test_dated_source_fills_undated_reading(self):
        self.importer.import_works(self.works)
        self.importer.import_entries([self._entry(date_read=None)])
        self.importer.import_entries([self._entry(date_read='2024-03-01')])
        readings = self._readings_a()
        self.assertEqual(len(readings), 1)
        self.assertEqual(str(readings.date_read), '2024-03-01')

    def test_undated_source_updates_existing_dated_reading(self):
        self.importer.import_works(self.works)
        self.importer.import_entries([self._entry(date_read='2024-03-01')])
        self.importer.import_entries([self._entry(date_read=None, rating=3)])
        readings = self._readings_a()
        self.assertEqual(len(readings), 1)
        self.assertEqual(str(readings.date_read), '2024-03-01')

    def test_different_dates_are_two_readings(self):
        self.importer.import_works(self.works)
        self.importer.import_entries([self._entry(date_read='2020-01-01')])
        self.importer.import_entries([self._entry(date_read='2024-03-01')])
        self.assertEqual(len(self._readings_a()), 2)

    def test_read_book_is_not_downgraded_to_to_read(self):
        self.importer.import_works(self.works)
        self.importer.import_entries([self._entry(status='read')])
        self.importer.import_entries([self._entry(status='to-read', rating=None)])
        self.assertEqual(self._readings_a().status, 'read')

    def test_dnf_corrects_undated_read_but_not_dated(self):
        self.importer.import_works(self.works)
        self.importer.import_entries([self._entry(status='read')])
        self.importer.import_entries([self._entry(status='dnf')])
        self.assertEqual(self._readings_a().status, 'dnf')
        self.importer.import_entries([self._entry(status='read', date_read='2024-03-01')])
        self.importer.import_entries([self._entry(status='reading')])
        self.assertEqual(self._readings_a().status, 'read')

    def test_tags_are_added_and_never_removed(self):
        self.importer.import_works(self.works)
        self.importer.import_entries([self._entry(tags=['bokkalender-2025'])])
        self.importer.import_entries([self._entry(tags=['bokkalender-2026'])])
        self.importer.import_entries([self._entry(tags=[])])
        self.assertEqual(sorted(self._readings_a().tag_ids.mapped('name')),
                         ['bokkalender-2025', 'bokkalender-2026'])

    def test_queued_entry_keeps_tags(self):
        self.importer.import_works(self.works)
        self.importer.import_entries([self._entry(
            person='TestB', title='Systrarna', author='Berg, Bo', tags=['bokklubb'])])
        queue = self.env['clio.reco.match.queue'].search([('user_id', '=', self.user_b.id)])
        queue.action_accept()
        reading = self.env['clio.reco.reading'].search([('user_id', '=', self.user_b.id)])
        self.assertEqual(reading.tag_ids.mapped('name'), ['bokklubb'])

    def test_manual_rating_is_not_overwritten(self):
        self.importer.import_works(self.works)
        work = self.importer._find_by_isbn('9789100000001')
        manual = self.env['clio.reco.rating'].create({
            'work_id': work.id, 'context_id': self.ctx_book.id, 'user_id': self.user_a.id,
            'score': 2, 'origin': 'manual'})
        self.importer.import_entries([self._entry(rating=5)])
        self.assertEqual(manual.score, 2)

    def test_unknown_person_is_counted_not_written(self):
        stats = self.importer.import_entries([self._entry(person='Okänd')])
        self.assertEqual(stats['unknown_person'], 1)
        self.assertFalse(self.env['clio.reco.reading'].search([('user_id', '=', self.user_a.id)]))

    def test_unmatched_title_creates_work(self):
        stats = self.importer.import_entries([self._entry(title='Helt ny titel', author='Ny, Författare')])
        self.assertEqual(stats['created_work'], 1)
        work = self.env['clio.media.work'].search([('name', '=', 'Helt ny titel')])
        self.assertEqual(work.author, 'Författare Ny')

    def test_uncertain_match_goes_to_queue_without_rating(self):
        self.importer.import_works(self.works)
        entry = self._entry(person='TestB', title='Systrarna', author='Berg, Bo', rating=5)
        stats = self.importer.import_entries([entry])
        self.importer.import_entries([entry])  # idempotent kö
        self.assertEqual(stats['queued'], 1)
        queue = self.env['clio.reco.match.queue'].search([('user_id', '=', self.user_b.id)])
        self.assertEqual(len(queue), 1)
        self.assertEqual(queue.reason, 'författare skiljer')
        self.assertFalse(self.env['clio.reco.rating'].search([('user_id', '=', self.user_b.id)]))
        queue.action_accept()
        self.assertEqual(queue.state, 'accepted')
        rating = self.env['clio.reco.rating'].search([('user_id', '=', self.user_b.id)])
        self.assertEqual((rating.score, rating.work_id), (5, queue.suggested_work_id))

    def test_queue_create_new_work(self):
        self.importer.import_works(self.works)
        self.importer.import_entries([self._entry(person='TestB', title='Systrarna', author='Berg, Bo')])
        queue = self.env['clio.reco.match.queue'].search([('user_id', '=', self.user_b.id)])
        queue.action_create_work()
        self.assertEqual(queue.state, 'created')
        self.assertNotEqual(queue.resolved_work_id, queue.suggested_work_id)
        self.assertEqual(queue.resolved_work_id.author, 'Bo Berg')
