from odoo import api, fields, models
from odoo.exceptions import UserError

# Kopian av medlemsuppgifterna. Fryses när stämman har börjat.
FRYSTA_FALT = {"stamma_id", "medlem_id", "property_ids", "partner_ids", "andelstal"}


class GsfStammaRad(models.Model):
    _name = "gsf.stamma.rad"
    _description = "Rad i röstlängden"
    _order = "stamma_id, medlem_id"
    _rec_name = "medlem_id"

    stamma_id = fields.Many2one("gsf.stamma", string="Stämma", required=True, ondelete="cascade", index=True)
    medlem_id = fields.Many2one("gsf.medlem", string="Medlem", required=True, ondelete="restrict", index=True)
    # Egna värden, inga related-fält: en senare synk får inte ändra en fryst rad.
    property_ids = fields.Many2many("property.property", string="Fastigheter")
    partner_ids = fields.Many2many("res.partner", string="Ägare")
    andelstal = fields.Float(string="Andelstal", digits=(10, 4))
    narvaro = fields.Selection(
        [("sjalv", "Närvarar själv"), ("ombud", "Genom ombud"), ("franvarande", "Frånvarande")],
        string="Närvaro", required=True, default="franvarande",
    )
    sparrad = fields.Boolean(string="Spärrad (obetalt)", help="LFS 48 §: får närvara men inte rösta.")
    rostetal_huvud = fields.Float(string="Röstetal huvudtal", digits=(10, 4))
    rostetal_andel = fields.Float(string="Röstetal andelstal", digits=(10, 4))

    _medlem_per_stamma = models.Constraint(
        "UNIQUE (stamma_id, medlem_id)", "Medlemmen finns redan i röstlängden."
    )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._kontrollera_ej_fryst()
        return records

    def write(self, vals):
        if FRYSTA_FALT & vals.keys():
            self._kontrollera_ej_fryst()
        res = super().write(vals)
        # En rad får inte heller flyttas in i en fryst röstlängd.
        if "stamma_id" in vals:
            self._kontrollera_ej_fryst()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_ej_fryst(self):
        self._kontrollera_ej_fryst()

    def _kontrollera_ej_fryst(self):
        if any(rad.stamma_id.state != "forberedelse" for rad in self):
            raise UserError(
                "Röstlängden är fryst: medlemmar, fastigheter, ägare och andelstal kan inte ändras."
            )
