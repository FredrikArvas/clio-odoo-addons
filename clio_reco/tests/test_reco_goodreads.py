import base64

from odoo.tests import TransactionCase, tagged

HEADER = 'Book Id,Title,Author,ISBN13,My Rating,Date Read,Date Added,Bookshelves,Exclusive Shelf'


def _row(title='Påhittade ön', author='Tora Testsson', isbn='9780000000001', rating='4',
         read='', shelves='', shelf='read'):
    return f'1,{title},{author},{isbn},{rating},{read},2020/07/12,{shelves},{shelf}'


def _file(*rows):
    return '\n'.join((HEADER,) + rows).encode('utf-8')


@tagged('post_install', '-at_install', 'clio_reco')
class TestRecoGoodreads(TransactionCase):
    """Goodreads-importen: går att köra om utan dubletter. Endast påhittade böcker."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.user = env['res.users'].create({
            'name': 'Läsare', 'login': 'gr_reader@test.local',
            'group_ids': [(6, 0, [env.ref('base.group_portal').id])]})
        cls.type_book = env.ref('clio_media.work_type_book')

    def _run(self, content, dry_run=False):
        return self.env['clio.reco.goodreads']._import_file(self.user, content, dry_run=dry_run)

    def _readings(self):
        return self.env['clio.reco.reading'].search([('user_id', '=', self.user.id)])

    def _ratings(self):
        return self.env['clio.reco.rating'].search([('user_id', '=', self.user.id)])

    def _work(self):
        return self.env['clio.media.work'].create(
            {'name': 'Påhittade ön', 'author': 'Tora Testsson', 'work_type_id': self.type_book.id})

    def test_import_twice_gives_no_duplicates(self):
        content = _file(_row(shelves='favoriter'))
        first = self._run(content)
        second = self._run(content)
        self.assertEqual((first['new_readings'], first['new_works'], first['ratings']), (1, 1, 1))
        self.assertEqual((second['new_readings'], second['new_works'], second['unchanged']), (0, 0, 1))
        self.assertEqual((len(self._readings()), self._ratings().score), (1, 4))

    def test_preview_writes_nothing(self):
        stats = self._run(_file(_row()), dry_run=True)
        self.assertEqual((stats['new_readings'], stats['ratings']), (1, 1))
        self.assertFalse(self._readings())
        self.assertFalse(self.env['clio.media.work'].search([('name', '=', 'Påhittade ön')]))

    def test_storytel_reading_keeps_source_and_format(self):
        work = self._work()
        self.env['clio.reco.reading'].create(
            {'user_id': self.user.id, 'work_id': work.id, 'date_read': '2025-03-01',
             'source': 'storytel', 'format': 'audio'})
        for read in ('', '2025/02/20'):
            self._run(_file(_row(read=read, shelves='favoriter')))
        reading = self._readings()
        self.assertEqual((len(reading), reading.source, reading.format, str(reading.date_read)),
                         (1, 'storytel', 'audio', '2025-03-01'))
        self.assertEqual(reading.tag_ids.mapped('name'), ['favoriter'])
        self.assertEqual(self._ratings().work_id, work)

    def test_uncertain_title_is_queued_once_and_resolved_work_is_used(self):
        self._work()
        content = _file(_row(author='Helt Annan'))
        self.assertEqual(self._run(content)['queued'], 1)
        self._run(content)
        queue = self.env['clio.reco.match.queue'].search([('user_id', '=', self.user.id)])
        self.assertEqual(len(queue), 1)
        queue.action_accept()
        self.assertEqual(self._run(content)['unchanged'], 1)
        self.assertEqual(len(self._readings()), 1)

    def test_wizard_preview_then_import(self):
        manager = self.env['res.users'].create({
            'name': 'Admin', 'login': 'gr_admin@test.local',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id,
                                  self.env.ref('clio_reco.group_clio_reco_manager').id])]})
        wizard = self.env['clio.reco.goodreads.wizard'].with_user(manager).create(
            {'user_id': self.user.id, 'file': base64.b64encode(_file(_row()))})
        wizard.action_preview()
        self.assertEqual(wizard.state, 'preview')
        self.assertFalse(self._readings())
        wizard.action_import()
        self.assertEqual((wizard.state, bool(wizard.file)), ('done', False))
        self.assertEqual(len(self._readings()), 1)
