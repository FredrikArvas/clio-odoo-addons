from odoo import fields, models


class GsfJubileumBildtyp(models.Model):
    _name = "gsf.jubileum.bildtyp"
    _description = "GSF Jubileum — Bildtyp"
    _order = "sequence, name"

    name = fields.Char(string="Namn", required=True, translate=False)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
