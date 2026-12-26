from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestRatingOverview(TransactionCase):

    def test_grouped_kanban(self):
        action = self.env.ref('clio_food_recipe.action_clio_food_recipe_rating')
        self.assertTrue(action.view_mode.startswith('kanban'))
        self.assertIn('search_default_group_recipe', action.context)
        views = self.env['clio.food.recipe.rating'].get_views(
            [(False, kind) for kind in ('kanban', 'list', 'form', 'pivot', 'graph', 'search')])
        # Ett draget kort skulle flytta raden till en annan kolumn.
        self.assertIn('records_draggable="0"', views['views']['kanban']['arch'])
        self.assertIn('name="group_recipe"', views['views']['search']['arch'])

    def test_has_chatter(self):
        self.assertIn('message_ids', self.env['clio.food.recipe.rating']._fields)
        arch = self.env['clio.food.recipe.rating'].get_views([(False, 'form')])['views']['form']['arch']
        self.assertIn('<chatter', arch)
