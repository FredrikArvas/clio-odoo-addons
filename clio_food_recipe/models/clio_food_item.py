from odoo import api, fields, models

from ..lib import ingredients


class ClioFoodItem(models.Model):
    _inherit = 'clio.food.item'

    contains_ids = fields.Many2many(
        'clio.food.item', 'clio_food_item_contains_rel', 'item_id', 'contained_id',
        string='Innehåller',
        help='För sammansatta födoämnen: pesto innehåller ost och nötter. '
             'Används när recept bedöms, inte i gästlistan.')

    @api.model
    def _vocabulary(self):
        items = self.search([])
        return ingredients.build_vocabulary(
            [(item.id, item.name, item.synonyms) for item in items])

    @api.model
    def _contains_map(self):
        items = self.with_context(active_test=False).search([('contains_ids', '!=', False)])
        return {item.id: item.contains_ids.ids for item in items}
