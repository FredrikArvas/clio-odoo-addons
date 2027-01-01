from odoo.tests.common import TransactionCase, tagged

from ..lib import resolve


@tagged('post_install', '-at_install')
class TestFoodTree(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        ref = cls.env.ref
        cls.Item = cls.env['clio.food.item']
        cls.nuts = ref('clio_food.item_nuts')
        cls.milk = ref('clio_food.item_milk')
        cls.oats = ref('clio_food.item_oats')
        cls.gluten = ref('clio_food.item_gluten')
        cls.seeds = ref('clio_food.group_nuts_seeds')
        cls.anna = cls.env['res.partner'].create({'name': 'Anna Gäst'})

    def _item(self, name, parent=None):
        return self.Item.create({'name': name, 'parent_id': parent.id if parent else False})

    def test_quick_create_sets_the_name(self):
        item_id, label = self.Item.name_create(' Körsbärstomat ')
        self.assertEqual(self.Item.browse(item_id).name, 'Körsbärstomat')
        self.assertEqual(label, 'Körsbärstomat')

    def _prefer(self, item, level):
        return self.env['clio.food.preference'].create(
            {'partner_id': self.anna.id, 'item_id': item.id, 'level': level})

    def _rule(self, item):
        rules = {p.item_id.id: p.level for p in self.anna.food_preference_ids}
        rule = resolve.effective_rule(item.id, rules, self.Item._parent_map())
        return rule and rule[0]

    def test_allergen_nodes_have_a_group(self):
        self.assertEqual(self.gluten.parent_id, self.env.ref('clio_food.group_cereals'))
        self.assertEqual(self.nuts.parent_id, self.seeds)
        self.assertFalse(self.seeds.allergen)

    def test_hand_added_item_gets_family_rule(self):
        flour = self._item('Skrädmjöl')
        self._prefer(self.gluten, 'allergy')
        self.assertFalse(self._rule(flour))
        self.Item._arrange_tree()
        self.assertEqual(flour.parent_id, self.oats)
        self.assertEqual(self._rule(flour), 'allergy')

    def test_moved_seeds_keep_the_nut_rule(self):
        pumpkin = self._item('Pumpafrön', self.nuts)
        self._prefer(self.nuts, 'allergy')
        self.Item._arrange_tree()
        self.assertEqual(pumpkin.parent_id, self.seeds)
        self.assertEqual(self._rule(pumpkin), 'allergy')
        self.Item._arrange_tree()
        self.assertEqual(len(self.anna.food_preference_ids), 2)

    def test_seed_without_rule_gets_no_row(self):
        pumpkin = self._item('Pumpafrön', self.nuts)
        self.Item._arrange_tree()
        self.assertEqual(pumpkin.parent_id, self.seeds)
        self.assertFalse(self.anna.food_preference_ids)

    def test_chosen_family_is_not_overwritten(self):
        own = self._item('Egen familj')
        potato = self._item('Potatis', own)
        self.Item._arrange_tree()
        self.assertEqual(potato.parent_id, own)

    def test_duplicate_is_merged_with_strictest_level(self):
        duplicate = self._item('Mjölkprotein', self.milk)
        self._prefer(duplicate, 'intolerance')
        self._prefer(self.milk, 'dislike')
        self.Item._arrange_tree()
        self.assertFalse(duplicate.active)
        self.assertEqual(self.anna.food_preference_ids.item_id, self.milk)
        self.assertEqual(self.anna.food_preference_ids.level, 'intolerance')
        self.assertEqual(self._rule(self.env.ref('clio_food.item_cheese')), 'intolerance')

    def test_rename_keeps_the_rule(self):
        shake = self._item('Vanlijshake')
        self._prefer(shake, 'avoid')
        self.Item._arrange_tree()
        self.assertEqual(shake.name, 'Vaniljshake')
        self.assertEqual(self._rule(shake), 'avoid')
