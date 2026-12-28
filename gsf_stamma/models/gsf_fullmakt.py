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
    granskning_orsak = fields.Selection(
        [("underskrift", "Underskrift saknas"), ("agarbyte", "Ägarbyte, medlemmen är avslutad")],
        string="Granskas för att", copy=False, tracking=True,
    )
    # En funktionär har godkänt trots saknad underskrift. Nollas när uppgifterna ändras.
    godkand = fields.Boolean(string="Godkänd efter granskning", copy=False, tracking=True)
    medlem_partner_ids = fields.Many2many(related="medlem_id.partner_ids", string="Medlemmens ägare")
    saknad_ids = fields.Many2many("res.partner", string="Saknar underskrift", compute="_compute_saknad")

    @api.depends("medlem_id.name", "ombud_id.name")
    def _compute_name(self):
        for rec in self:
            rec.name = f"{rec.medlem_id.name or ''} → {rec.ombud_id.name or ''}"

    @api.depends("medlem_id.partner_ids", "signer_ids", "ombud_id", "typ", "stamma_id", "state")
    def _compute_saknad(self):
        for rec in self:
            rec.saknad_ids = rec._saknade()

    def _saknade(self):
        """Ägare som inte skrivit under. Flera blanketter till samma ombud räknas ihop."""
        self.ensure_one()
        syskon = self.search([
            ("medlem_id", "=", self.medlem_id.id), ("ombud_id", "=", self.ombud_id.id),
            ("typ", "=", self.typ), ("stamma_id", "=", self.stamma_id.id),
            ("state", "!=", "aterkallad"),
        ]) if self.medlem_id and self.ombud_id else self.browse()
        return self.medlem_id.partner_ids - (self | syskon).signer_ids - self.ombud_id

    def _overlappar(self, annan):
        langt_fram = fields.Date.to_date("9999-12-31")
        return (self.date_issued <= (annan.date_until or langt_fram)
                and annan.date_issued <= (self.date_until or langt_fram))

    @api.constrains("medlem_id", "ombud_id", "typ", "stamma_id", "date_issued", "date_until", "state")
    def _check_ombud(self):
        """LFS 49 §: ett ombud per medlem, och ett begränsat antal medlemmar per ombud."""
        levande = [("state", "!=", "aterkallad"), ("medlem_id.active", "=", True)]
        for rec in self:
            if rec.state == "aterkallad" or not rec.medlem_id.active:
                continue
            for annan in self.search(levande + [("medlem_id", "=", rec.medlem_id.id), ("typ", "=", rec.typ),
                                                ("ombud_id", "!=", rec.ombud_id.id)]):
                if (annan.stamma_id == rec.stamma_id) if rec.typ == "engang" else rec._overlappar(annan):
                    raise ValidationError(
                        f"Medlemmen har redan en fullmakt till {annan.ombud_id.name}. Återkalla den först."
                    )
            if rec.typ == "staende" and rec.ombud_id not in rec.medlem_id.partner_ids:
                # Utan bestämd stämma gäller lagens tal, en medlem.
                for annan in self.search(levande + [("typ", "=", "staende"), ("ombud_id", "=", rec.ombud_id.id),
                                                    ("medlem_id", "!=", rec.medlem_id.id)]):
                    if rec.ombud_id not in annan.medlem_id.partner_ids and rec._overlappar(annan):
                        raise ValidationError(
                            f"{rec.ombud_id.name} har redan en stående fullmakt för {annan.medlem_id.name}."
                        )
            stammor = rec.stamma_id if rec.typ == "engang" else self.env["gsf.stamma"].search(
                [("state", "!=", "stangd")])
            for stamma in stammor:
                galler = stamma._fullmakter()
                if rec not in galler.get(rec.medlem_id.id, self.browse()):
                    continue
                foretrader = [
                    fm.medlem_id for fm in (f[:1] for f in galler.values())
                    if fm.ombud_id == rec.ombud_id and fm.medlem_id.active
                    and rec.ombud_id not in fm.medlem_id.partner_ids
                ]
                if len(foretrader) > stamma.max_fullmakter:
                    raise ValidationError(
                        f"{rec.ombud_id.name} kan inte företräda fler än {stamma.max_fullmakter} "
                        f"annan medlem på {stamma.name}."
                    )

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
        records._kontrollera_underskrifter(records.medlem_id)
        records._stam_av_rader(records.medlem_id)
        return records

    def write(self, vals):
        vals = dict(vals)
        if vals.get("date_revoked"):
            vals.setdefault("state", "aterkallad")
        if vals.get("state") in ("aktiv", "granskas"):
            vals["date_revoked"] = False
        andrade = {"signer_ids", "medlem_id", "ombud_id", "typ", "stamma_id"} & vals.keys()
        if andrade:
            vals.setdefault("godkand", False)
        medlemmar = self.medlem_id
        if vals.get("state") == "aktiv":
            vals["granskning_orsak"] = False
            if not andrade:
                vals["godkand"] = True
        res = super().write(vals)
        if vals.get("state") == "aterkallad":
            utan_datum = self.filtered(lambda r: not r.date_revoked)
            super(GsfFullmakt, utan_datum).write({"date_revoked": fields.Date.context_today(self)})
        if "attachment_ids" in vals:
            self._link_attachments()
        medlemmar |= self.medlem_id
        if andrade or vals.get("state") == "aterkallad":
            self._kontrollera_underskrifter(medlemmar)
        if andrade or {"state", "date_issued", "date_until"} & vals.keys():
            self._stam_av_rader(medlemmar)
        return res

    def _kontrollera_underskrifter(self, medlemmar):
        """Flagga fullmakter där underskrift saknas, och släpp dem som blivit kompletta."""
        for rec in self.search([("medlem_id", "in", medlemmar.ids), ("state", "!=", "aterkallad")]):
            saknade = rec._saknade()
            if saknade and rec.state == "aktiv" and not rec.godkand:
                super(GsfFullmakt, rec).write({"state": "granskas", "granskning_orsak": "underskrift"})
            elif not saknade and rec.state == "granskas" and rec.granskning_orsak == "underskrift":
                super(GsfFullmakt, rec).write({"state": "aktiv", "granskning_orsak": False})

    def _stam_av_rader(self, medlemmar):
        self.env["gsf.stamma.rad"].search([
            ("medlem_id", "in", medlemmar.ids), ("narvaro", "=", "ombud"),
            ("stamma_id.state", "!=", "stangd"),
        ])._stam_av_fullmakt()

    def _flagga_agarbyte(self):
        self.filtered(lambda r: r.state != "aterkallad").write(
            {"state": "granskas", "granskning_orsak": "agarbyte"}
        )

    def action_godkann(self):
        return self.filtered(lambda r: r.state == "granskas").write({"state": "aktiv"})

    def action_aterkalla(self):
        return self.write({"state": "aterkallad"})

    def _link_attachments(self):
        """Knyt filerna till fullmakten så att åtkomsten följer behörigheten på den.

        En uppladdad fil utan res_id kan annars bara läsas av den som laddade upp den.
        """
        for rec in self:
            loose = rec.attachment_ids.filtered(lambda a: not a.res_id)
            if loose:
                loose.write({"res_model": rec._name, "res_id": rec.id, "public": False})
