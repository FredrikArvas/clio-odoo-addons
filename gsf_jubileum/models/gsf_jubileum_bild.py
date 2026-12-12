from odoo import fields, models


class GsfJubileumBild(models.Model):
    _name = "gsf.jubileum.bild"
    _description = "GSF Jubileum — Bild"
    _order = "sequence, id"

    fastighet_id = fields.Many2one(
        "gsf.jubileum.fastighet",
        string="Fastighet",
        required=True,
        ondelete="cascade",
        index=True,
    )
    sequence = fields.Integer(default=10)
    bildtyp = fields.Selection(
        [
            ("karta",          "Fastighetskarta"),
            ("foto_exteriör",  "Foto — exteriör"),
            ("foto_interiör",  "Foto — interiör"),
            ("foto_historiskt","Foto — historiskt"),
            ("övrigt",         "Övrigt"),
        ],
        string="Bildtyp",
        default="foto_exteriör",
        required=True,
    )
    bild = fields.Image(
        string="Bild",
        max_width=2000,
        max_height=2000,
    )
    filnamn = fields.Char(string="Filnamn")
    bildtext = fields.Char(
        string="Bildtext",
        help="Bildtext som används i jubileumsskriften.",
    )
    kommentar = fields.Char(
        string="Intern kommentar",
        help="Redaktörens interna notat — syns ej i publikationen.",
    )
    godkand = fields.Boolean(
        string="Godkänd för publicering",
        default=False,
    )
