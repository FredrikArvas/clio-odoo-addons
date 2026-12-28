from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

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
    fullmakt_id = fields.Many2one(
        "gsf.fullmakt", string="Använd fullmakt", ondelete="restrict", copy=False, index=True,
    )
    fullmakt_ombud_id = fields.Many2one(
        "res.partner", string="Fullmakt till", compute="_compute_fullmakt_ombud",
    )
    rostetal_huvud = fields.Float(
        string="Röstetal huvudtal", digits=(10, 4), compute="_compute_rostetal", store=True,
    )
    rostetal_andel = fields.Float(
        string="Röstetal andelstal", digits=(10, 4), compute="_compute_rostetal", store=True,
    )

    _medlem_per_stamma = models.Constraint(
        "UNIQUE (stamma_id, medlem_id)", "Medlemmen finns redan i röstlängden."
    )

    def _rostberattigad(self):
        """Närvarande, själv eller genom ombud, och inte spärrad."""
        self.ensure_one()
        return self.narvaro != "franvarande" and not self.sparrad

    @api.depends("narvaro", "sparrad", "andelstal", "stamma_id.rad_ids.narvaro",
                 "stamma_id.rad_ids.sparrad", "stamma_id.rad_ids.andelstal")
    def _compute_rostetal(self):
        """LFS 49 §: i andelstalsmetoden högst en femtedel av de röstberättigades tal.

        Taket räknas en gång, på summan före kapning.
        """
        tak = {stamma: stamma._andelstal_bas() / 5 for stamma in self.stamma_id}
        for rad in self:
            rostar = rad._rostberattigad()
            rad.rostetal_huvud = 1.0 if rostar else 0.0
            rad.rostetal_andel = min(rad.andelstal, tak.get(rad.stamma_id, 0.0)) if rostar else 0.0

    def action_sjalv(self):
        return self.write({"narvaro": "sjalv"})

    def action_ombud(self):
        return self.write({"narvaro": "ombud"})

    def action_franvarande(self):
        return self.write({"narvaro": "franvarande"})

    @api.depends("stamma_id", "medlem_id", "fullmakt_id")
    def _compute_fullmakt_ombud(self):
        galler = {stamma: stamma._fullmakter() for stamma in self.stamma_id}
        for rad in self:
            fm = rad.fullmakt_id or galler.get(rad.stamma_id, {}).get(rad.medlem_id.id)
            rad.fullmakt_ombud_id = fm[:1].ombud_id if fm else False

    def _valj_fullmakt(self, stamma, medlem):
        galler = stamma._fullmakter().get(medlem.id, self.env["gsf.fullmakt"])
        return galler.filtered(lambda f: f.state == "aktiv")[:1]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("narvaro") == "ombud" and not vals.get("fullmakt_id"):
                vals["fullmakt_id"] = self._valj_fullmakt(
                    self.env["gsf.stamma"].browse(vals["stamma_id"]),
                    self.env["gsf.medlem"].browse(vals["medlem_id"]),
                ).id
        records = super().create(vals_list)
        records._kontrollera_ej_fryst()
        return records

    def write(self, vals):
        if FRYSTA_FALT & vals.keys():
            self._kontrollera_ej_fryst()
        if vals.get("narvaro") == "ombud" and not vals.get("fullmakt_id"):
            res = True
            for rad in self:
                fm = rad.fullmakt_id or self._valj_fullmakt(rad.stamma_id, rad.medlem_id)
                res = super(GsfStammaRad, rad).write(dict(vals, fullmakt_id=fm.id))
        else:
            # En ägare som kommer själv går före ombudet.
            if vals.get("narvaro") in ("sjalv", "franvarande"):
                vals = dict(vals, fullmakt_id=False)
            res = super().write(vals)
        # En rad får inte heller flyttas in i en fryst röstlängd.
        if "stamma_id" in vals:
            self._kontrollera_ej_fryst()
        return res

    @api.constrains("narvaro", "fullmakt_id")
    def _check_fullmakt(self):
        for rad in self:
            fm = rad.fullmakt_id
            if rad.narvaro != "ombud":
                if fm:
                    raise ValidationError("Fullmakten används bara när närvaron är Genom ombud.")
                continue
            if not fm or fm.state != "aktiv" or fm not in rad.stamma_id._fullmakter().get(rad.medlem_id.id, fm.browse()):
                raise ValidationError(
                    f"Det finns ingen godkänd fullmakt för {rad.medlem_id.name} på den här stämman."
                )
            rad._kontrollera_ombudstak()

    def _kontrollera_ombudstak(self):
        for rad in self:
            ombud = rad.fullmakt_id.ombud_id
            if ombud in rad.partner_ids:
                continue
            foretradda = rad.stamma_id.rad_ids.filtered(
                lambda r: r.narvaro == "ombud" and r.fullmakt_id.ombud_id == ombud and ombud not in r.partner_ids
            )
            if len(foretradda) > rad.stamma_id.max_fullmakter:
                raise ValidationError(
                    f"{ombud.name} företräder redan {rad.stamma_id.max_fullmakter} annan medlem på stämman."
                )

    def _stam_av_fullmakt(self):
        """Anropas när fullmakter ändrats. Närvaro genom ombud får inte vila på en som inte gäller."""
        for rad in self:
            fm = rad.fullmakt_id
            galler = rad.stamma_id._fullmakter().get(rad.medlem_id.id, fm.browse())
            # Flaggan för ägarbyte river inte en redan gjord incheckning.
            if fm in galler and fm.granskning_orsak != "underskrift":
                rad._kontrollera_ombudstak()
                continue
            annan = galler.filtered(lambda f: f.state == "aktiv" and f.ombud_id == fm.ombud_id)[:1]
            if annan:
                rad.write({"fullmakt_id": annan.id})
            else:
                rad.write({"narvaro": "franvarande"})
                rad.stamma_id.message_post(
                    body=f"{rad.medlem_id.name}: fullmakten gäller inte längre, närvaron är satt till Frånvarande."
                )

    @api.ondelete(at_uninstall=False)
    def _unlink_ej_fryst(self):
        self._kontrollera_ej_fryst()

    def _kontrollera_ej_fryst(self):
        if any(rad.stamma_id.state != "forberedelse" for rad in self):
            raise UserError(
                "Röstlängden är fryst: medlemmar, fastigheter, ägare och andelstal kan inte ändras."
            )
