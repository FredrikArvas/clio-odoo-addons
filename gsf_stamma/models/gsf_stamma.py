from odoo import fields, models


class GsfStamma(models.Model):
    _name = "gsf.stamma"
    _description = "Föreningsstämma"
    _inherit = ["mail.thread"]
    _order = "date desc"

    name = fields.Char(string="Namn", required=True)
    date = fields.Date(string="Datum", required=True, index=True, copy=False)
    typ = fields.Selection(
        [("ordinarie", "Ordinarie"), ("extra", "Extra")],
        string="Typ", required=True, default="ordinarie",
    )
    state = fields.Selection(
        [("forberedelse", "Förberedelse"), ("pagar", "Pågår"), ("stangd", "Stängd")],
        string="Status", required=True, default="forberedelse", copy=False, tracking=True,
    )
    max_fullmakter = fields.Integer(
        string="Max fullmakter per ombud", required=True, default=1,
        help="LFS 49 §: ett ombud får inte företräda mer än en medlem.",
    )
    rad_ids = fields.One2many("gsf.stamma.rad", "stamma_id", string="Röstlängd")

    _max_fullmakter_positive = models.Constraint(
        "CHECK (max_fullmakter >= 1)", "Minst en fullmakt per ombud."
    )
