from odoo import api, fields, models
from odoo.exceptions import AccessError

FUNKTIONAR = "gsf_stamma.group_funktionar"


class PropertyProperty(models.Model):
    _inherit = "property.property"

    gsf_andelstal = fields.Float(string="Andelstal", digits=(10, 4), copy=False, tracking=True)

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get("gsf_andelstal") for vals in vals_list):
            self._check_andelstal_behorighet()
        return super().create(vals_list)

    def write(self, vals):
        if "gsf_andelstal" in vals:
            self._check_andelstal_behorighet()
        return super().write(vals)

    def _check_andelstal_behorighet(self):
        # property_mgmt låter alla interna användare ändra fastigheter.
        if not self.env.su and not self.env.user.has_group(FUNKTIONAR):
            raise AccessError("Bara stämmofunktionärer får ändra andelstal.")
