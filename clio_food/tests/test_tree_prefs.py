from odoo.tests.common import TransactionCase, tagged

from ..lib.suggestions import SUGGESTIONS


@tagged('post_install', '-at_install')
class TestFoodTreePreferences(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        ref = cls.env.ref
        cls.group = ref('clio_food.group_nuts_seeds')
        cls.nuts = ref('clio_food.item_nuts')
        cls.almond = ref('clio_food.item_almond')
        cls.anna = cls.env['res.partner'].create({'name': 'Anna Gäst'})
        cls.anna.food_consent_date = '2026-12-28 12:00:00'

    def _rows(self):
        return {p.item_id: p.level for p in self.anna.food_preference_ids}

    def _node(self, item):
        nodes = self.env['clio.food.item']._tree_for(self.anna)
        while nodes:
            node = nodes.pop()
            if node['id'] == item.id:
                return node
            nodes += node['children']

    def test_set_change_and_remove(self):
        self.assertEqual(self.nuts._set_level(self.anna, 'like'), 'saved')
        self.assertEqual(self.nuts._set_level(self.anna, 'dislike'), 'saved')
        self.assertEqual(self._rows(), {self.nuts: 'dislike'})
        self.assertEqual(self.nuts._set_level(self.anna, False), 'removed')
        self.assertFalse(self._rows())

    def test_weakening_asks_and_strengthening_does_not(self):
        self.nuts._set_level(self.anna, 'avoid')
        self.assertEqual(self.nuts._set_level(self.anna, 'allergy'), 'saved')
        for level in ('intolerance', 'avoid', 'dislike', False):
            self.assertEqual(self.nuts._set_level(self.anna, level), 'confirm')
        self.assertEqual(self._rows(), {self.nuts: 'allergy'})
        self.assertEqual(self.nuts._set_level(self.anna, False, confirmed=True), 'removed')

    def test_under_an_exclusion_only_tolerance_or_own_exclusion(self):
        self.group._set_level(self.anna, 'allergy')
        self.assertEqual(self.almond._set_level(self.anna, 'like'), 'refused')
        self.assertEqual(self.almond._set_level(self.anna, 'ok'), 'confirm')
        self.assertEqual(self.almond._set_level(self.anna, 'ok', confirmed=True), 'saved')
        self.assertEqual(self.almond._set_level(self.anna, False), 'removed')

    def test_tree_shows_inherited_rule_and_counts(self):
        self.nuts._set_level(self.anna, 'intolerance')
        node = self._node(self.almond)
        self.assertEqual(node['inherited'], ('intolerance', 'Nötter'))
        self.assertTrue(node['is_excluded'])
        self.assertFalse(node['own'])
        self.assertEqual(self._node(self.group)['count'], 1)
        self.assertIsNone(self._node(self.nuts)['inherited'])

    def test_unknown_level_is_refused(self):
        self.assertEqual(self.nuts._set_level(self.anna, 'hittepå'), 'refused')
        self.assertFalse(self._rows())

    def test_suggestions_hide_what_already_exists(self):
        Item = self.env['clio.food.item']
        names = [name for name, _parent in Item._suggestions()]
        self.assertIn('Kiwi', names)
        Item.create({'name': 'kiwi'})
        Item.create({'name': 'Kalkonkött', 'synonyms': 'kalkon'})
        names = [name for name, _parent in Item._suggestions()]
        self.assertNotIn('Kiwi', names)
        self.assertNotIn('Kalkon', names)

    def test_every_suggestion_has_a_family(self):
        for reference in SUGGESTIONS:
            self.assertTrue(self.env.ref(reference, raise_if_not_found=False), reference)
