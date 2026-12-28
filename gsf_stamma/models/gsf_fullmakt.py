from odoo import api, fields, models
from odoo.exceptions import ValidationError


class GsfFullmakt(models.Model):
    _name = "gsf.fullmakt"
    _description = "Fullmakt"
    _inherit = ["mail.thread"]
    _order = "date_issued desc, id desc"

    name = fields.Char(string="Fullmakt", compute="_compute_name", store=True)
    medlem_id = fields.Many2one(
        "gsf.medlem", string="Medlem", required=True, ondelete="restrict", index=True, tracking=True,
    )
    signer_ids = fields.Many2many("res.partner", "gsf_fullmakt_signer_rel", string="Undertecknande ägare")
    ombud_id = fields.Many2one("res.partner", string="Ombud", required=True, index=True, tracking=True)
    typ = fields.Selection(
        [("engang", "Engångs"), ("staende", "Stående")],
        string="Typ", required=True, default="engang", tracking=True,
    )
    stamma_id = fields.Many2one("gsf.stamma", string="Stämma", ondelete="restrict", index=True, tracking=True)
    date_issued = fields.Date(string="Utfärdad", required=True, default=fields.Date.context_today)
    date_until = fields.Date(string="Giltig till", tracking=True)
    date_revoked = fields.Date(string="Återkallad", copy=False, tracking=True)
    state = fields.Selection(
        [("aktiv", "Aktiv"), ("granskas", "Att granska"), ("aterkallad", "Återkallad")],
        string="Status", required=True, default="aktiv", copy=False, tracking=True,
    )
    attachment_ids = fields.Many2many("ir.attachment", string="Skannade dokument", copy=False)

    @api.depends("medlem_id.name", "ombud_id.name")
    def _compute_name(self):
        for rec in self:
            rec.name = f"{rec.medlem_id.name or ''} → {rec.ombud_id.name or ''}"

    @api.constrains("typ", "stamma_id")
    def _check_stamma(self):
        for rec in self:
            if rec.typ == "engang" and not rec.stamma_id:
                raise ValidationError("En engångsfullmakt måste gälla en bestämd stämma.")

    @api.constrains("date_issued", "date_until")
    def _check_dates(self):
        for rec in self:
            if rec.date_until and rec.date_until < rec.date_issued:
                raise ValidationError("Giltig till kan inte vara före utfärdandedatum.")

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._link_attachments()
        return records

    def write(self, vals):
        res = super().write(vals)
        if "attachment_ids" in vals:
            self._link_attachments()
        return res

    def _link_attachments(self):
        """Knyt filerna till fullmakten så att åtkomsten följer behörigheten på den.

        En uppladdad fil utan res_id kan annars bara läsas av den som laddade upp den.
        """
        for rec in self:
            loose = rec.attachment_ids.filtered(lambda a: not a.res_id)
            if loose:
                loose.write({"res_model": rec._name, "res_id": rec.id, "public": False})
