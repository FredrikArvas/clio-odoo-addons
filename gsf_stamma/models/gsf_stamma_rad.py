from odoo import fields, models


class GsfStammaRad(models.Model):
    _name = "gsf.stamma.rad"
    _description = "Rad i röstlängden"
    _order = "stamma_id, medlem_id"
    _rec_name = "medlem_id"

    stamma_id = fields.Many2one("gsf.stamma", string="Stämma", required=True, ondelete="cascade", index=True)
    medlem_id = fields.Many2one("gsf.medlem", string="Medlem", required=True, ondelete="restrict", index=True)
    # Egna värden, inga related-fält: raden ska kunna frysas (steg 3).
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
