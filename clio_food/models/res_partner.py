from odoo import fields, models

FOOD_GROUP = 'clio_food.group_clio_food_user'


class ResPartner(models.Model):
    _inherit = 'res.partner'

    food_preference_ids = fields.One2many(
        'clio.food.preference', 'partner_id', string='Matpreferenser', groups=FOOD_GROUP)
    food_confirmed_date = fields.Date(
        string='Matuppgifter bekräftade', groups=FOOD_GROUP, copy=False,
        help='Tomt betyder att vi inte vet, inte att personen saknar allergier.')

    def action_food_confirm(self):
        self.write({'food_confirmed_date': fields.Date.context_today(self)})

    def action_food_clear(self):
        """Ta bort alla matuppgifter om personen, inklusive historik."""
        self.food_preference_ids.unlink()
        self.write({'food_confirmed_date': False})
