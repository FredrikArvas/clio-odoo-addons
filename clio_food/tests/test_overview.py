from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestMembershipOverview(TransactionCase):

    def test_grouped_kanban(self):
        action = self.env.ref('clio_food.action_clio_food_membership')
        self.assertTrue(action.view_mode.startswith('kanban'))
        self.assertIn('search_default_group_circle', action.context)
        views = self.env['clio.food.membership'].get_views(
            [(False, kind) for kind in ('kanban', 'list', 'form', 'pivot', 'graph', 'search')])
        # Ett draget kort skulle flytta raden till en annan kolumn.
        self.assertIn('records_draggable="0"', views['views']['kanban']['arch'])
        self.assertIn('name="group_circle"', views['views']['search']['arch'])

    def test_has_chatter(self):
        self.assertIn('message_ids', self.env['clio.food.membership']._fields)
        arch = self.env['clio.food.membership'].get_views([(False, 'form')])['views']['form']['arch']
        self.assertIn('<chatter', arch)
