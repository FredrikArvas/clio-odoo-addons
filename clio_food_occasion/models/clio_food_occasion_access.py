"""Vem som ser ett tillfälle i portalen.

Reglerna ligger här och inte i modellrättigheter: portalanvändare har ingen
modellrätt, och i administrationen ser alla med Mat-behörighet allt.
"""
from odoo import api, models


class ClioFoodOccasion(models.Model):
    _inherit = 'clio.food.occasion'

    @api.model
    def _visible_domain(self, partner):
        """Deltagarna, den som lade in tillfället och värdarna för dess sällskap."""
        return [
            '|', '|',
            ('participant_ids', 'in', partner.ids),
            ('create_uid', 'in', partner.sudo().user_ids.ids),
            ('circle_ids.host_ids', 'in', partner.ids),
        ]
