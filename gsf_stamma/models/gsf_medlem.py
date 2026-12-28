from odoo import api, fields, models
from odoo.exceptions import ValidationError


class GsfMedlem(models.Model):
    _name = "gsf.medlem"
    _description = "Medlem i samfälligheten"
    _inherit = ["mail.thread"]
    _order = "name"

    name = fields.Char(string="Medlem", compute="_compute_name", store=True)
    property_ids = fields.Many2many("property.property", string="Fastigheter")
    partner_ids = fields.Many2many("res.partner", string="Ägare")
    date_from = fields.Date(string="Giltig från", tracking=True, copy=False)
    date_to = fields.Date(string="Giltig till", tracking=True, copy=False)
    active = fields.Boolean(string="Aktiv", default=True, tracking=True)
    andelstal = fields.Float(string="Andelstal", digits=(10, 4), compute="_compute_andelstal", store=True)

    def write(self, vals):
        avslutas = self.filtered("active") if "active" in vals and not vals["active"] else self.browse()
        res = super().write(vals)
        if avslutas:
            self.env["gsf.fullmakt"].search([("medlem_id", "in", avslutas.ids)])._flagga_agarbyte()
        return res

    @api.depends("property_ids.code", "property_ids.name", "partner_ids.name")
    def _compute_name(self):
        for rec in self:
            fastigheter = ", ".join(sorted(p.code or p.name or "" for p in rec.property_ids))
            agare = ", ".join(sorted(p.name or "" for p in rec.partner_ids))
            rec.name = " – ".join(t for t in (fastigheter, agare) if t) or "Ny medlem"

    @api.depends("property_ids.gsf_andelstal")
    def _compute_andelstal(self):
        for rec in self:
            rec.andelstal = sum(rec.property_ids.mapped("gsf_andelstal"))

    @api.constrains("date_from", "date_to")
    def _check_dates(self):
        for rec in self:
            if rec.date_from and rec.date_to and rec.date_to < rec.date_from:
                raise ValidationError("Giltig till kan inte vara före giltig från.")
