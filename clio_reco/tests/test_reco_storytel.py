import base64
from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged

from ..lib import libris

HEADER = ('Kund-ID,Titel,Bokens ISBN,Bokens längd,Bokens teckenmängd,Bokposition,Format,'
          'Startdatum,Senaste bokmärket skapades')


def _row(title, isbn, position='100%', bookmark='2025-03-01', account='111'):
    return f'{account},{title},{isbn},01:00:00,,{position},Ljudbok,2025-01-01T10:00:00Z,{bookmark}T10:00:00Z'


def _file(*rows):
    return '\n'.join((HEADER,) + rows).encode('utf-8')


@tagged('post_install', '-at_install', 'clio_reco')
class TestRecoStorytel(TransactionCase):
    """Storytel-importen: går att köra om utan dubletter. Endast påhittade böcker."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        portal = env.ref('base.group_portal')
        cls.user = env['res.users'].create({
            'name': 'Lyssnare', 'login': 'listener@test.local', 'group_ids': [(6, 0, [portal.id])]})
        cls.other = env['res.users'].create({
            'name': 'Annan', 'login': 'other@test.local', 'group_ids': [(6, 0, [portal.id])]})
        cls.type_book = env.ref('clio_media.work_type_book')
        cls.importer = env['clio.reco.storytel']
        env['clio.reco.isbn'].create([
            {'isbn': '9780000000001', 'state': 'found', 'author': 'Testsson, Tora'},
            {'isbn': '9780000000002', 'state': 'found', 'author': 'Testsson, Tora'},
        ])

    def _run(self, content, user=None, dry_run=False):
        return self.importer._import_file(user or self.user, content, dry_run=dry_run)

    def _readings(self):
        return self.env['clio.reco.reading'].search([('user_id', '=', self.user.id)])

    def test_import_twice_gives_no_duplicates(self):
        content = _file(_row('Påhittade ön', '9780000000001'),
                        _row('Påhittade ön', '9780000000002', '40%'))
        first = self._run(content)
        second = self._run(content)
        self.assertEqual((first['new_readings'], first['new_works']), (1, 1))
        self.assertEqual((second['new_readings'], second['new_works'], second['unchanged']), (0, 0, 1))
        self.assertEqual(len(self._readings()), 1)
        self.assertEqual(self._readings().work_id.author, 'Tora Testsson')

    def test_preview_writes_nothing(self):
        stats = self._run(_file(_row('Påhittade ön', '9780000000001')), dry_run=True)
        self.assertEqual(stats['new_readings'], 1)
        self.assertFalse(self._readings())
        self.assertFalse(self.env['clio.media.work'].search([('name', '=', 'Påhittade ön')]))
        self.assertFalse(self.env['clio.reco.person.map'].search([('user_id', '=', self.user.id)]))

    def test_later_export_updates_and_read_date_stays(self):
        self._run(_file(_row('Påhittade ön', '9780000000001', '40%', '2020-01-01')))
        self.assertEqual(self._readings().status, 'dnf')
        self._run(_file(_row('Påhittade ön', '9780000000001', '100%', '2025-03-01')))
        self._run(_file(_row('Påhittade ön', '9780000000001', '20%', '2025-09-09')))
        reading = self._readings()
        self.assertEqual(len(reading), 1)
        self.assertEqual((reading.status, reading.progress, str(reading.date_read)),
                         ('read', 100.0, '2025-03-01'))

    def test_book_waits_without_author_and_comes_later(self):
        content = _file(_row('Okänd bok', '9780000000009'))
        self.assertEqual(self._run(content)['waiting'], 1)
        self.assertFalse(self._readings())
        lookup = self.env['clio.reco.isbn'].search([('isbn', '=', '9780000000009')])
        self.assertEqual(lookup.state, 'pending')
        found = {'author': 'Ek, Erik', 'year': 2000, 'title': 'x'}
        # Cronjobbet committar, vilket tester inte får.
        with patch.object(libris, 'lookup', return_value=found), \
                patch.object(type(self.env['ir.cron']), '_commit_progress', return_value=1.0):
            self.env['clio.reco.isbn']._cron_lookup()
        self.assertEqual(lookup.state, 'found')
        self.assertEqual(self._run(content)['new_readings'], 1)

    def test_reading_from_other_source_is_not_duplicated(self):
        work = self.env['clio.media.work'].create(
            {'name': 'Påhittade ön', 'author': 'Tora Testsson', 'work_type_id': self.type_book.id})
        self.env['clio.reco.reading'].create(
            {'user_id': self.user.id, 'work_id': work.id, 'date_read': '2025-02-20',
             'source': 'goodreads'})
        content = _file(_row('Påhittade ön', '9780000000001'))
        self.assertEqual(self._run(content)['unchanged'], 1)
        self.assertEqual((len(self._readings()), self._readings().source), (1, 'goodreads'))

    def test_uncertain_title_is_queued_once_and_resolved_work_is_used(self):
        self.env['clio.media.work'].create(
            {'name': 'Påhittade ön', 'author': 'Helt Annan', 'work_type_id': self.type_book.id})
        content = _file(_row('Påhittade ön', '9780000000001'))
        self.assertEqual(self._run(content)['queued'], 1)
        self._run(content)
        queue = self.env['clio.reco.match.queue'].search([('user_id', '=', self.user.id)])
        self.assertEqual(len(queue), 1)
        queue.action_accept()
        self.assertEqual(self._run(content)['new_readings'], 0)
        self.assertEqual(len(self._readings()), 1)

    def test_wrong_account_is_rejected(self):
        self._run(_file(_row('Påhittade ön', '9780000000001')))
        with self.assertRaises(UserError):
            self._run(_file(_row('Påhittade ön', '9780000000001', account='222')))
        with self.assertRaises(UserError):
            self._run(_file(_row('Påhittade ön', '9780000000001')), user=self.other)

    def test_wizard_preview_then_import_for_managers_only(self):
        manager = self.env['res.users'].create({
            'name': 'Admin', 'login': 'reco_admin@test.local',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id,
                                  self.env.ref('clio_reco.group_clio_reco_manager').id])]})
        content = base64.b64encode(_file(_row('Påhittade ön', '9780000000001')))
        wizard = self.env['clio.reco.storytel.wizard'].with_user(manager).create(
            {'user_id': self.user.id, 'file': content})
        wizard.action_preview()
        self.assertEqual(wizard.state, 'preview')
        self.assertFalse(self._readings())
        wizard.action_import()
        self.assertEqual((wizard.state, bool(wizard.file)), ('done', False))
        self.assertEqual(len(self._readings()), 1)
        curator = self.env['res.users'].create({
            'name': 'Kurator', 'login': 'curator@test.local',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id,
                                  self.env.ref('clio_reco.group_clio_reco_curator').id])]})
        with self.assertRaises(AccessError):
            self.env['clio.reco.storytel.wizard'].with_user(curator).create(
                {'user_id': self.user.id, 'file': content})
