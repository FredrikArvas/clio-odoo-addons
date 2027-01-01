"""Dryckesregistret: varje dryck finns en gång och tillfällena väljer ur det."""
from odoo import api, fields, models


def exact_pattern(text):
    """Texten som mönster för =ilike: lika oavsett versaler, utan jokertecken."""
    return text.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')


class ClioFoodBeverage(models.Model):
    _name = 'clio.food.beverage'
    _description = 'Dryck i registret'
    _inherit = ['mail.thread']
    _order = 'name, vintage, id'

    name = fields.Char(string='Namn', required=True, tracking=True)
    producer_id = fields.Many2one('res.partner', string='Producent', tracking=True)
    # Text: många drycker saknar årgång, och "NV" förekommer på etiketter.
    vintage = fields.Char(string='Årgång', size=8, tracking=True)
    image = fields.Image(string='Bild', max_width=1200, max_height=1200)
    note = fields.Text(string='Anteckningar')
    drink_ids = fields.One2many('clio.food.drink', 'beverage_id', string='Tillfällen')
    occasion_count = fields.Integer(
        string='Antal tillfällen', compute='_compute_occasion_count', store=True)

    @api.depends('drink_ids.occasion_id')
    def _compute_occasion_count(self):
        for beverage in self:
            beverage.occasion_count = len(beverage.drink_ids.occasion_id)

    @api.depends('name', 'producer_id.name', 'vintage')
    def _compute_display_name(self):
        for beverage in self:
            parts = (beverage.name, beverage.producer_id.name, beverage.vintage)
            beverage.display_name = ', '.join(part for part in parts if part)

    @api.model
    def _find_or_create(self, name, producer, vintage):
        """Samma namn, producent och årgång är samma dryck."""
        found = self.search([
            ('name', '=ilike', exact_pattern(name)),
            ('producer_id', '=', producer.id or False),
            ('vintage', '=', vintage or False)], limit=1)
        return found or self.create(
            {'name': name, 'producer_id': producer.id, 'vintage': vintage or False})
