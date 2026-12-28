from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestFoodGuide(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        ref = cls.env.ref
        cls.group = ref('clio_food.group_nuts_seeds')
        cls.nuts = ref('clio_food.item_nuts')
        cls.almond = ref('clio_food.item_almond')
        cls.anna = cls.env['res.partner'].create({'name': 'Anna Gäst'})
        cls.anna.food_consent_date = '2026-12-28 12:00:00'

    def _guide(self, source='parent'):
        action = self.anna.action_food_guide()
        guide = self.env['clio.food.guide'].browse(action['res_id'])
        guide.source = source
        return guide

    def _line(self, guide, item):
        return guide.line_ids.filtered(lambda line: line.item_id == item)

    def _click(self, guide, item, level):
        self._line(guide, item).with_context(food_level=level).action_set()

    def _rows(self):
        return {p.item_id: (p.level, p.source) for p in self.anna.food_preference_ids}

    def test_one_level_at_a_time(self):
        guide = self._guide()
        self.assertFalse(guide.line_ids.item_id.parent_id)
        self._line(guide, self.group).action_open()
        self.assertEqual(guide.node_id, self.group)
        self.assertEqual(guide.line_ids[0].item_id, self.group)
        self.assertFalse(guide.line_ids[0].can_open)
        self.assertEqual(set(guide.line_ids[1:].item_id), set(self.group.child_ids))
        guide.action_up()
        self.assertFalse(guide.node_id)

    def test_next_group_walks_the_level(self):
        guide = self._guide()
        roots = guide.line_ids.item_id.filtered('child_ids')
        self._line(guide, roots[0]).action_open()
        self.assertEqual(guide.next_node_id, roots[1])
        guide.action_next()
        self.assertEqual(guide.node_id, roots[1])

    def test_next_group_skips_items_without_members(self):
        guide = self._guide()
        self._line(guide, self.group).action_open()
        self._line(guide, self.nuts).action_open()
        # Sesam har inget under sig och är ingen grupp att gå till.
        self.assertFalse(guide.next_node_id)

    def test_click_saves_with_source_and_second_click_removes(self):
        guide = self._guide('relative')
        self._click(guide, self.group, 'like')
        self.assertEqual(self._rows(), {self.group: ('like', 'relative')})
        self.assertEqual(self._line(guide, self.group).own, 'like')
        self._click(guide, self.group, 'like')
        self.assertFalse(self._rows())

    def test_source_is_required(self):
        guide = self._guide(False)
        with self.assertRaises(UserError):
            self._click(guide, self.group, 'like')
        self.assertFalse(self._rows())

    def test_weakening_needs_a_yes(self):
        self.group._set_level(self.anna, 'allergy', source='self')
        guide = self._guide('assumed')
        self._click(guide, self.group, 'allergy')
        line = self._line(guide, self.group)
        self.assertIn('personen själv', line.question)
        self.assertEqual(self._rows(), {self.group: ('allergy', 'self')})
        line.action_cancel()
        self.assertFalse(self._line(guide, self.group).question)
        self._click(guide, self.group, 'allergy')
        self._line(guide, self.group).action_confirm()
        self.assertFalse(self._rows())

    def test_confirmed_change_keeps_the_new_level(self):
        self.group._set_level(self.anna, 'allergy', source='parent')
        guide = self._guide()
        self._click(guide, self.group, 'dislike')
        self.assertNotIn('personen själv', self._line(guide, self.group).question)
        self._line(guide, self.group).action_confirm()
        self.assertEqual(self._rows(), {self.group: ('dislike', 'parent')})

    def test_inherited_rule_is_shown(self):
        self.nuts._set_level(self.anna, 'intolerance')
        guide = self._guide()
        self._line(guide, self.group).action_open()
        self.assertEqual(self._line(guide, self.group).choice_count, 1)
        self._line(guide, self.nuts).action_open()
        line = self._line(guide, self.almond)
        self.assertTrue(line.is_excluded)
        self.assertEqual(line.inherited, 'Ärvt: Intolerans (Nötter)')

    def test_hidden_list_is_refused(self):
        user = new_test_user(self.env, 'matanvandare', groups='clio_food.group_clio_food_user')
        with self.assertRaises(AccessError):
            self.anna.with_user(user).action_food_guide()

    def test_own_list_is_allowed_for_a_food_user(self):
        user = new_test_user(self.env, 'matanvandare', groups='clio_food.group_clio_food_user')
        action = user.partner_id.with_user(user).action_food_guide()
        guide = self.env['clio.food.guide'].with_user(user).browse(action['res_id'])
        guide.source = 'assumed'
        self._click(guide, self.group, 'avoid')
        self.assertEqual(guide.line_ids.filtered(lambda line: line.item_id == self.group).own, 'avoid')
