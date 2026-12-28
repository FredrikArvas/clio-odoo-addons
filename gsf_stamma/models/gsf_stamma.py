import io
import re

import xlsxwriter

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

    antal_narvarande = fields.Integer(string="Närvarande medlemmar", compute="_compute_summor")
    antal_rostberattigade = fields.Integer(string="Röstberättigade", compute="_compute_summor")
    andelstal_bas = fields.Float(string="Andelstal i basen", digits=(10, 4), compute="_compute_summor")
    andelstal_tak = fields.Float(string="Tak per medlem", digits=(10, 4), compute="_compute_summor")
    summa_rostetal_andel = fields.Float(
        string="Summa röstetal andelstal", digits=(10, 4), compute="_compute_summor",
    )

    _max_fullmakter_positive = models.Constraint(
        "CHECK (max_fullmakter >= 1)", "Minst en fullmakt per ombud."
    )

    @api.depends("rad_ids.narvaro", "rad_ids.sparrad", "rad_ids.andelstal", "rad_ids.rostetal_andel")
    def _compute_summor(self):
        for rec in self:
            rec.antal_narvarande = len(rec.rad_ids.filtered(lambda r: r.narvaro != "franvarande"))
            rec.antal_rostberattigade = len(rec.rad_ids.filtered(lambda r: r._rostberattigad()))
            rec.andelstal_bas = rec._andelstal_bas()
            rec.andelstal_tak = rec.andelstal_bas / 5
            rec.summa_rostetal_andel = sum(rec.rad_ids.mapped("rostetal_andel"))

    def _andelstal_bas(self):
        """Andelstalet för de närvarande röstberättigade. Spärrade ingår inte."""
        self.ensure_one()
        return sum(self.rad_ids.filtered(lambda r: r._rostberattigad()).mapped("andelstal"))

    def action_incheckning(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": f"Incheckning {self.name}",
            "res_model": "gsf.stamma.rad",
            "view_mode": "list,kanban",
            "views": [
                (self.env.ref("gsf_stamma.view_gsf_incheckning_list").id, "list"),
                (self.env.ref("gsf_stamma.view_gsf_incheckning_kanban").id, "kanban"),
            ],
            "search_view_id": self.env.ref("gsf_stamma.view_gsf_incheckning_search").id,
            "domain": [("stamma_id", "=", self.id)],
        }

    def action_skriv_ut(self):
        self.ensure_one()
        return self.env.ref("gsf_stamma.action_report_rostlangd").report_action(self)

    def action_excel(self):
        self.ensure_one()
        return {"type": "ir.actions.act_url", "url": f"/gsf_stamma/rostlangd/{self.id}/xlsx", "target": "self"}

    def _rostlangd_tabell(self):
        """Raderna för utskrift, i fastighetsordning och med Vägfas kolumner."""
        self.ensure_one()

        def naturlig(text):
            return [(0, int(d), "") if d.isdigit() else (1, 0, d) for d in re.split(r"(\d+)", text) if d]

        bas = self._andelstal_bas()
        tabell = []
        for rad in self.rad_ids:
            fastigheter = sorted(rad.property_ids, key=lambda p: naturlig(p.code or p.name or ""))
            tabell.append({
                "agare": ", ".join(sorted(rad.partner_ids.mapped("name"))),
                "fastighet": ", ".join(p.code or p.name or "" for p in fastigheter),
                "adress": ", ".join(dict.fromkeys(p.street for p in fastigheter if p.street)),
                # Vägfas visar andelstalet gånger 100, och röstetalet som andel av basen.
                "samm": round(rad.andelstal * 100, 4),
                "andel": rad.rostetal_andel / bas if bas else 0.0,
                "narvarande": "Ja" if rad.narvaro != "franvarande" else "",
                "fullmakt": rad.fullmakt_id.ombud_id.name or "" if rad.narvaro == "ombud" else "",
                "huvud": rad.rostetal_huvud,
                "sparrad": "Ja" if rad.sparrad else "",
            })
        return sorted(tabell, key=lambda r: naturlig(r["fastighet"]))

    def _rostlangd_xlsx(self):
        self.ensure_one()
        self.check_access("read")
        kolumner = [
            ("Ägare", "agare", 60), ("Fastighet", "fastighet", 28), ("Belägenhetsadress", "adress", 30),
            ("Samm. röster", "samm", 14), ("Röstetal inkl. 20%-regeln", "andel", 24),
            ("Närvarande", "narvarande", 12), ("Fullmakt", "fullmakt", 28),
            ("Röstetal huvudtal", "huvud", 18), ("Spärrad", "sparrad", 9),
        ]
        buffer = io.BytesIO()
        bok = xlsxwriter.Workbook(buffer, {"in_memory": True})
        blad = bok.add_worksheet("Omröstning")
        fet = bok.add_format({"bold": True})
        procent = bok.add_format({"num_format": "0.00%"})
        for k, (rubrik, _nyckel, bredd) in enumerate(kolumner):
            blad.set_column(k, k, bredd)
            blad.write_string(0, k, rubrik, fet)
        for i, rad in enumerate(self._rostlangd_tabell(), start=1):
            for k, (_rubrik, nyckel, _bredd) in enumerate(kolumner):
                varde = rad[nyckel]
                if nyckel == "andel":
                    if rad["narvarande"]:
                        blad.write_number(i, k, varde, procent)
                elif isinstance(varde, str):
                    # write_string: ett namn som börjar med "=" får inte bli en formel.
                    blad.write_string(i, k, varde)
                else:
                    blad.write_number(i, k, varde)
        blad.freeze_panes(1, 0)
        bok.close()
        return buffer.getvalue()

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
