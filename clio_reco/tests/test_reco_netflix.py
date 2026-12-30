import base64

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

RATING_HEADER = 'Profile Name,Title Name,Rating Type,Star Value,Thumbs Value,Event Utc Ts'


def _view(title, day='1/2/25'):
    return f'"{title}","{day}"'


def _episode(number, day='1/2/25'):
    return _view(f'Påhittad serie: Säsong 1: Del {number}', day)


def _file(*rows, header='Title,Date'):
    return '\n'.join((header,) + rows).encode('utf-8')


def _ratings(*rows):
    return _file(*rows, header=RATING_HEADER)


@tagged('post_install', '-at_install', 'clio_reco')
class TestRecoNetflix(TransactionCase):
    """Netflix-importen: verkstyper, betyg och omkörning. Endast påhittade titlar."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        portal = cls.env.ref('base.group_portal')
        cls.user = cls.env['res.users'].create({
            'name': 'Tittare', 'login': 'viewer@test.local', 'group_ids': [(6, 0, [portal.id])]})
        cls.importer = cls.env['clio.reco.netflix']

    def _run(self, content, dry_run=False, **kwargs):
        return self.importer._import_file(self.user, content, dry_run=dry_run, **kwargs)

    def _readings(self):
        return self.env['clio.reco.reading'].search([('user_id', '=', self.user.id)])

    def _work(self, name):
        return self.env['clio.media.work'].search([('name', '=', name)])

    def test_film_and_series_twice_without_duplicates(self):
        content = _file(_view('Påhittad film'), _episode(1), _episode(2), _episode(3))
        first = self._run(content)
        second = self._run(content)
        self.assertEqual((first['new_readings'], first['new_works']), (2, 2))
        self.assertEqual((second['new_readings'], second['unchanged']), (0, 2))
        series = self._work('Påhittad serie')
        self.assertEqual(series.work_type_id.code, 'series')
        reading = self._readings().filtered(lambda r: r.work_id == series)
        self.assertEqual((reading.status, reading.episode_count, reading.format),
                         ('read', 3, 'video'))

    def test_more_episodes_update_the_same_reading(self):
        self._run(_file(_episode(1)))
        self.assertEqual(self._readings().status, 'dnf')
        self._run(_file(_episode(1), _episode(2), _episode(3, '2/3/25')))
        reading = self._readings()
        self.assertEqual((len(reading), reading.status, str(reading.date_read)),
                         (1, 'read', '2025-02-03'))

    def test_preview_writes_nothing(self):
        stats = self._run(_file(_view('Påhittad film')), dry_run=True)
        self.assertEqual(stats['new_readings'], 1)
        self.assertFalse(self._readings())
        self.assertFalse(self._work('Påhittad film'))

    def test_similar_title_becomes_its_own_work(self):
        self._run(_file(_view('Hemligheten'), _view('Hemligheten: Fortsättningen')))
        self.assertEqual(len(self._readings().work_id), 2)

    def test_ratings_use_film_context_and_keep_manual(self):
        content = _file(_view('Påhittad film'))
        kwargs = {'profile': 'Vera', 'ratings': _ratings(
            'Vera,Påhittad film,thumb,,3,2024-01-01 10:00:00',
            'Vera,Osedd film,thumb,,1,2024-01-01 10:00:00')}
        self.assertEqual(self._run(content, **kwargs)['ratings'], 2)
        rating = self.env['clio.reco.rating'].search(
            [('user_id', '=', self.user.id), ('work_id', '=', self._work('Påhittad film').id)])
        self.assertEqual((rating.score, rating.context_id),
                         (5, self.env.ref('clio_reco.context_filmbetyg')))
        self.assertEqual(len(self._readings()), 1)
        rating.write({'score': 2, 'origin': 'manual'})
        self.assertEqual(self._run(content, **kwargs)['kept_ratings'], 1)
        self.assertEqual(rating.score, 2)

    def test_manual_reading_keeps_its_source(self):
        work = self.env['clio.media.work'].create(
            {'name': 'Påhittad film',
             'work_type_id': self.env.ref('clio_media.work_type_film').id})
        self.env['clio.reco.reading'].create(
            {'user_id': self.user.id, 'work_id': work.id, 'date_read': '2025-01-20'})
        self._run(_file(_view('Påhittad film')))
        self.assertEqual((len(self._readings()), self._readings().source), (1, 'manual'))

    def test_ratings_need_a_profile_that_exists(self):
        content = _file(_view('Påhittad film'))
        ratings = _ratings('Vera,Påhittad film,thumb,,2,2024-01-01 10:00:00')
        with self.assertRaises(UserError):
            self._run(content, ratings=ratings)
        with self.assertRaises(UserError):
            self._run(content, ratings=ratings, profile='Saknas')

    def test_wizard_empties_files_after_import(self):
        manager = self.env['res.users'].create({
            'name': 'Admin', 'login': 'netflix_admin@test.local',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id,
                                  self.env.ref('clio_reco.group_clio_reco_manager').id])]})
        wizard = self.env['clio.reco.netflix.wizard'].with_user(manager).create({
            'user_id': self.user.id, 'profile': 'Vera',
            'file': base64.b64encode(_file(_view('Påhittad film'))),
            'ratings_file': base64.b64encode(_ratings())})
        wizard.action_preview()
        self.assertFalse(self._readings())
        wizard.action_import()
        self.assertEqual((wizard.state, bool(wizard.file), bool(wizard.ratings_file)),
                         ('done', False, False))
        self.assertEqual(len(self._readings()), 1)

    def test_catalog_only_creates_works_without_links(self):
        content = _file(_view('Påhittad film'), _episode(1))
        maps = self.env['clio.reco.person.map']
        before = (self.env['clio.reco.reading'].search_count([]),
                  self.env['clio.reco.rating'].search_count([]), maps.search_count([]))
        preview = self.importer._import_catalog(content)
        self.assertEqual(preview['new_works'], 2)
        self.assertFalse(self._work('Påhittad film'))
        first = self.importer._import_catalog(content, dry_run=False)
        second = self.importer._import_catalog(content, dry_run=False)
        self.assertEqual((first['new_works'], second['new_works']), (2, 0))
        self.assertEqual(self._work('Påhittad serie').work_type_id.code, 'series')
        self.assertEqual(before, (self.env['clio.reco.reading'].search_count([]),
                                  self.env['clio.reco.rating'].search_count([]),
                                  maps.search_count([])))

    def test_wizard_without_person_needs_catalog_only(self):
        manager = self.env['res.users'].create({
            'name': 'Admin', 'login': 'catalog_admin@test.local',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id,
                                  self.env.ref('clio_reco.group_clio_reco_manager').id])]})
        wizard = self.env['clio.reco.netflix.wizard'].with_user(manager).create({
            'file': base64.b64encode(_file(_view('Påhittad film')))})
        with self.assertRaises(UserError):
            wizard.action_preview()
        wizard.catalog_only = True
        wizard.action_preview()
        wizard.action_import()
        self.assertEqual((wizard.state, bool(wizard.file)), ('done', False))
        self.assertTrue(self._work('Påhittad film'))
        self.assertFalse(self._readings())

    def test_not_seen_survives_reimport(self):
        content = _file(_view('Påhittad film'))
        self._run(content)
        work = self._work('Påhittad film')
        self.env['clio.reco.queue']._answer(self.user, work, 'not_read')
        again = self._run(content)
        self.assertEqual((again['unchanged'], self._readings().status), (1, 'not_seen'))

    def test_blocked_title_is_not_imported_again(self):
        content = _file(_view('Påhittad film'), _view('Annan film'))
        self._run(content)
        self._work('Påhittad film')._reco_block('test')
        self.assertFalse(self._work('Påhittad film'))
        self.assertEqual(len(self._readings()), 1)
        kwargs = {'profile': 'Vera', 'ratings': _ratings('Vera,Påhittad film,thumb,,3,2024-01-01 10:00:00')}
        stats = self._run(content, **kwargs)
        self.assertEqual((stats['blocked'], stats['new_works'], stats['ratings']), (1, 0, 0))
        self.assertEqual(self.importer._import_catalog(content, dry_run=False)['blocked'], 1)
        self.assertFalse(self._work('Påhittad film'))
