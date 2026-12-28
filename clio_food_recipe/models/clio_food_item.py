from odoo import Command, api, fields, models

from ..lib import ingredients

# (namn i gemener, det födoämnet innehåller)
CONTENTS = [
    ('mjölkchoklad', 'clio_food.item_milk'),
    ('chokladshake', 'clio_food.item_milk'),
    ('vaniljshake', 'clio_food.item_milk'),
    ('bröd', 'clio_food.item_wheat'),
]


class ClioFoodItem(models.Model):
    _inherit = 'clio.food.item'

    contains_ids = fields.Many2many(
        'clio.food.item', 'clio_food_item_contains_rel', 'item_id', 'contained_id',
        string='Innehåller',
        help='För sammansatta födoämnen: pesto innehåller ost och nötter. '
             'Används när recept bedöms, inte i gästlistan.')

    @api.model
    def _vocabulary(self):
        items = self.search([('is_group', '=', False)])
        return ingredients.build_vocabulary(
            [(item.id, item.name, item.synonyms) for item in items])

    @api.model
    def _add_contents(self):
        """Innehåll för handinlagda födoämnen, när en databas uppgraderas."""
        for name, contained in CONTENTS:
            item = self._by_reference(name)
            if item:
                item.contains_ids = [Command.link(self.env.ref(contained).id)]
        sauces = self.env.ref('clio_food_recipe.group_sauces')
        for xml_name in ('item_pesto', 'item_mayonnaise', 'item_worcestershire'):
            sauce = self.env.ref(f'clio_food_recipe.{xml_name}')
            if not sauce.parent_id:
                sauce.parent_id = sauces
        duplicate = self._by_reference('mjölkprotein')
        if duplicate and not duplicate.active:
            lines = self.env['clio.food.recipe.line'].search([('item_ids', 'in', duplicate.ids)])
            lines.item_ids = [Command.link(self.env.ref('clio_food.item_milk').id)]

    @api.model
    def _contains_map(self):
        items = self.with_context(active_test=False).search([('contains_ids', '!=', False)])
        return {item.id: item.contains_ids.ids for item in items}
