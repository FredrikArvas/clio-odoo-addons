from odoo import api, fields, models
from odoo.exceptions import UserError

# Tillåtna statusbyten. En stämma går ett steg i taget.
STATUSBYTEN = {("forberedelse", "pagar"), ("pagar", "forberedelse"), ("pagar", "stangd"), ("stangd", "pagar")}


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

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get("state", "forberedelse") != "forberedelse" for vals in vals_list):
            raise UserError("En ny stämma börjar i status Förberedelse.")
        return super().create(vals_list)

    def write(self, vals):
        if "state" in vals:
            self._byt_status(vals["state"])
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_bara_i_forberedelse(self):
        if any(rec.state != "forberedelse" for rec in self):
            raise UserError("En påbörjad eller stängd stämma kan inte raderas, röstlängden ska finnas kvar.")

    def _byt_status(self, ny):
        """Kontrollera statusbytet. Körs före skrivningen, medan raderna ännu går att ändra."""
        for rec in self.filtered(lambda r: r.state != ny):
            if (rec.state, ny) not in STATUSBYTEN:
                raise UserError("Statusen går ett steg i taget: Förberedelse, Pågår, Stängd.")
            if rec.state == "forberedelse":
                rec._uppdatera_rostlangd()
            elif ny == "forberedelse" and any(r.narvaro != "franvarande" for r in rec.rad_ids):
                # Annars kunde en ny start skriva över röstlängden under pågående stämma.
                raise UserError("Närvaro är registrerad, stämman kan inte gå tillbaka till Förberedelse.")

    def _fullmakter(self):
        """{medlem-id: fullmakterna som gäller på stämman}. Engångs går före stående."""
        self.ensure_one()
        hittade = self.env["gsf.fullmakt"].search([
            ("state", "!=", "aterkallad"),
            "|", "&", ("typ", "=", "engang"), ("stamma_id", "=", self.id),
            "&", ("typ", "=", "staende"), ("date_issued", "<=", self.date),
            "|", ("date_until", "=", False), ("date_until", ">=", self.date),
        ])
        galler = {}
        for fm in hittade.sorted(lambda f: (f.typ != "engang", f.id)):
            if fm.typ == "engang" and fm.date_until and fm.date_until < self.date:
                continue
            tidigare = galler.get(fm.medlem_id.id)
            if not tidigare:
                galler[fm.medlem_id.id] = fm
            elif tidigare[0].typ == fm.typ:
                galler[fm.medlem_id.id] = tidigare | fm
        return galler

    def action_skapa_rostlangd(self):
        for rec in self:
            if rec.state != "forberedelse":
                raise UserError("Röstlängden är fryst när stämman har börjat.")
            rec._uppdatera_rostlangd()
        return True

    def _uppdatera_rostlangd(self):
        """Gör raderna lika med de aktiva medlemmarna.

        Närvaro och spärr ligger kvar på medlemmar som redan har en rad. Rader för
        avslutade medlemmar tas bort och noteras i loggen.
        """
        self.ensure_one()
        self.check_access("write")
        medlemmar = self.env["gsf.medlem"].search([("active", "=", True)])
        rader = {rad.medlem_id.id: rad for rad in self.rad_ids}
        nya = []
        for medlem in medlemmar:
            vals = {
                "property_ids": [fields.Command.set(medlem.property_ids.ids)],
                "partner_ids": [fields.Command.set(medlem.partner_ids.ids)],
                "andelstal": medlem.andelstal,
            }
            rad = rader.pop(medlem.id, None)
            if rad:
                rad.write(vals)
            else:
                nya.append(dict(vals, stamma_id=self.id, medlem_id=medlem.id))

        bort = self.env["gsf.stamma.rad"].browse([rad.id for rad in rader.values()])
        if bort:
            notis = []
            for rad in bort:
                tillagg = " (var spärrad)" if rad.sparrad else ""
                notis.append(f"{rad.medlem_id.name}{tillagg}")
            self.message_post(body="Borttagna ur röstlängden, medlemmen är avslutad: " + "; ".join(notis))
            # Funktionärer får inte radera för hand, men en avslutad medlem ska bort.
            bort.sudo().unlink()
        self.env["gsf.stamma.rad"].create(nya)
