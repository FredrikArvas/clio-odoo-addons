from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestFoodNeutralAndForms(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        ref = cls.env.ref
        cls.group = ref('clio_food.group_nuts_seeds')
        cls.nuts = ref('clio_food.item_nuts')
        cls.mushroom = ref('clio_food.item_mushroom')
        cls.anna = cls.env['res.partner'].create({'name': 'Anna Gäst'})
        cls.anna.food_consent_date = '2026-12-28 12:00:00'

    def _row(self, item):
        return self.anna.food_preference_ids.filtered(lambda p: p.item_id == item)

    def _guests(self):
        rows = self.env['clio.food.guestlist']._summary_values(self.anna)
        return {r['item_id']: r['guests'] for r in rows}

    def test_neutral_is_saved_but_not_listed(self):
        self.assertEqual(self.mushroom._set_level(self.anna, 'neutral'), 'saved')
        self.assertEqual(self._row(self.mushroom).level, 'neutral')
        self.assertNotIn(self.mushroom.id, self._guests())

    def test_neutral_never_lifts_a_family_rule(self):
        self.nuts._set_level(self.anna, 'neutral')
        self.assertEqual(self.group._set_level(self.anna, 'allergy'), 'saved')
        self.assertIn(self.group.id, self._guests())
        self.assertNotIn('tål', self._guests()[self.group.id])
        self.nuts._set_level(self.anna, False)
        self.assertEqual(self.nuts._set_level(self.anna, 'neutral'), 'refused')

    def test_from_exclusion_to_neutral_asks(self):
        self.mushroom._set_level(self.anna, 'avoid')
        self.assertEqual(self.mushroom._set_level(self.anna, 'neutral'), 'confirm')

    def test_forms_are_toggled_and_shown_to_the_cook(self):
        self.mushroom._set_level(self.anna, 'avoid')
        self.assertEqual(self.mushroom._toggle_form(self.anna, 'ok_blended'), 'saved')
        self.assertIn('äter inte; går bra mixad', self._guests()[self.mushroom.id])
        self.mushroom._toggle_form(self.anna, 'ok_flour')
        self.assertIn('går bra mixad eller som mjöl', self._guests()[self.mushroom.id])
        self.mushroom._toggle_form(self.anna, 'ok_blended')
        self.assertFalse(self._row(self.mushroom).ok_blended)

    def test_forms_are_refused_for_allergy_and_without_a_choice(self):
        self.assertEqual(self.mushroom._toggle_form(self.anna, 'ok_blended'), 'invalid')
        self.mushroom._set_level(self.anna, 'allergy')
        self.assertEqual(self.mushroom._toggle_form(self.anna, 'ok_blended'), 'invalid')
        with self.assertRaises(ValidationError):
            self._row(self.mushroom).ok_blended = True

    def test_forms_are_dropped_when_the_level_becomes_stricter(self):
        self.mushroom._set_level(self.anna, 'avoid')
        self.mushroom._toggle_form(self.anna, 'ok_blended')
        self.mushroom._set_level(self.anna, 'allergy')
        self.assertFalse(self._row(self.mushroom).ok_blended)

    def test_unknown_form_is_refused(self):
        self.mushroom._set_level(self.anna, 'dislike')
        self.assertEqual(self.mushroom._toggle_form(self.anna, 'level'), 'invalid')

    def test_guide_toggles_and_records_the_source(self):
        self.mushroom._set_level(self.anna, 'dislike')
        action = self.anna.action_food_guide()
        guide = self.env['clio.food.guide'].browse(action['res_id'])
        guide.source = 'parent'
        guide._toggle_form(self.mushroom, 'ok_flour')
        row = self._row(self.mushroom)
        self.assertEqual((row.ok_flour, row.source), (True, 'parent'))
