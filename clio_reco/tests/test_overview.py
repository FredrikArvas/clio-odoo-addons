from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install', 'clio_reco')
class TestRecoOverviews(TransactionCase):
    """Menyerna Personer, Böcker, Medlemmar och Taggar."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.user = env['res.users'].create({'name': 'Översikt', 'login': 'overview@test.local'})
        env['clio.reco.person.map'].create({'user_id': cls.user.id, 'label': 'Översikt'})
        cls.group = env['clio.reco.group'].create(
            {'name': 'Testklubben', 'kind': 'bookclub', 'member_ids': [(6, 0, cls.user.ids)]})
        cls.tag = env['clio.reco.tag'].create({'name': 'testtagg'})
        book_type = env.ref('clio_media.work_type_book')
        for number, status in enumerate(('read', 'to-read', 'to-read')):
            work = env['clio.media.work'].create({'name': f'Bok {number}', 'work_type_id': book_type.id})
            env['clio.reco.reading'].create({
                'user_id': cls.user.id, 'work_id': work.id, 'status': status,
                'tag_ids': [(4, cls.tag.id)] if status == 'read' else []})
        env.flush_all()

    def test_every_menu_loads_all_its_views(self):
        for name in ('person', 'book', 'membership', 'tag'):
            action = self.env.ref(f'clio_reco.action_clio_reco_{name}')
            kinds = action.view_mode.split(',') + ['search']
            self.env[action.res_model].get_views([(False, kind) for kind in kinds])

    def test_person_counts(self):
        person = self.env['clio.reco.person'].search([('user_id', '=', self.user.id)])
        self.assertEqual((person.read_count, person.to_read_count, person.rating_count), (1, 2, 0))
        self.assertEqual(person.action_view_readings()['domain'], [('user_id', '=', self.user.id)])

    def test_person_without_mapping_is_listed(self):
        reader = self.env['res.users'].create({
            'name': 'Utan mappning', 'login': 'unmapped@test.local',
            'group_ids': [(6, 0, [self.env.ref('base.group_portal').id])]})
        work = self.env['clio.media.work'].create(
            {'name': 'Ensam bok', 'work_type_id': self.env.ref('clio_media.work_type_book').id})
        self.env['clio.reco.reading'].create({'user_id': reader.id, 'work_id': work.id})
        person = self.env['clio.reco.person'].search([('user_id', '=', reader.id)])
        self.assertEqual((person.name, person.read_count, person.rating_count), ('Utan mappning', 1, 0))

    def test_membership_and_tag(self):
        rows = self.env['clio.reco.membership'].search([('group_id', '=', self.group.id)])
        self.assertEqual(rows.user_id, self.user)
        self.assertEqual(self.tag.reading_count, 1)

    def test_person_menu_is_closed_to_curators(self):
        curator = self.env['res.users'].create({
            'name': 'Kurator', 'login': 'curator@test.local',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id,
                                  self.env.ref('clio_reco.group_clio_reco_curator').id])]})
        self.assertFalse(self.env['clio.reco.person'].with_user(curator).has_access('read'))
        self.assertFalse(self.env['clio.reco.membership'].with_user(curator).has_access('read'))
        self.assertTrue(self.env['clio.reco.tag'].with_user(curator).has_access('read'))

    def test_app_opens_a_page_not_a_dialog(self):
        # En dialog som startsida byter aldrig app, och då nås inga menyer.
        action = self.env.ref('clio_reco.menu_clio_reco_root').action
        self.assertTrue(action)
        self.assertNotEqual(action.target, 'new')
