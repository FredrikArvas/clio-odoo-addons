import base64
import io

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.pdf import PdfReader

MAX_AGARE = 8
# Mått i procent av sidan. Raderna räknas från rubriken "Underskrift" på blanketten.
FALT_X = 10.3
FALT_BREDD = 27.0
FALT_HOJD = 3.4
FORSTA_RADEN = 1.22
RADAVSTAND = 3.73
# Uppgifter som står i dokumentet som skrivs under.
I_DOKUMENTET = ("medlem_id", "ombud_id", "typ", "stamma_id", "date_until")


class GsfFullmakt(models.Model):
    _inherit = "gsf.fullmakt"

    sign_request_id = fields.Many2one("sign.oca.request", string="Senaste signering", copy=False, readonly=True)
    digitalt_signerat_ids = fields.Many2many(
        "res.partner", "gsf_fullmakt_digital_rel", string="Skrivit under digitalt", copy=False, readonly=True,
    )
    signering_pagar = fields.Boolean(compute="_compute_signering", compute_sudo=True)
    kan_skickas = fields.Boolean(compute="_compute_signering", compute_sudo=True)
    signering_status = fields.Char(string="Signering", compute="_compute_signering", compute_sudo=True)

    def _ej_underskrivna(self):
        """Medlemmens ägare som varken skrivit under eller själva är ombud."""
        self.ensure_one()
        agare = self.medlem_id.partner_ids.sorted(lambda p: p.name or "")
        return agare - self.signer_ids - self.ombud_id

    @api.depends("state", "signer_ids", "ombud_id", "medlem_id.partner_ids.email",
                 "sign_request_id.state", "sign_request_id.signer_ids.signed_on")
    def _compute_signering(self):
        for rec in self:
            begaran = rec.sign_request_id
            pagar = begaran.state == "0_sent"
            kvar = rec._ej_underskrivna()
            rec.signering_pagar = pagar
            rec.kan_skickas = bool(
                not pagar and rec.state != "aterkallad" and kvar.filtered("email")
            )
            delar = []
            if pagar:
                vantar = begaran.signer_ids.filtered(lambda s: not s.signed_on)
                delar.append(
                    f"Skickad för signering: {begaran.signed_count} av {begaran.signer_count} har skrivit under. "
                    f"Väntar på {', '.join(vantar.mapped('partner_id.name'))}."
                )
            utan_epost = kvar.filtered(lambda p: not p.email)
            if utan_epost and rec.state != "aterkallad" and (begaran or rec.kan_skickas):
                delar.append(f"Saknar e-post, får skriva under på papper: {', '.join(utan_epost.mapped('name'))}.")
            rec.signering_status = " ".join(delar) or False

    def _signeringsdokument(self):
        self.ensure_one()
        report = self.env["ir.actions.report"].sudo().with_context(gsf_digitalt=True)
        return report._render_qweb_pdf("gsf_stamma_sign.report_fullmakt", self.ids)[0]

    @api.model
    def _forsta_radens_lage(self, pdf):
        """Var första underskriftsraden börjar, i procent från sidans överkant."""
        sidor = PdfReader(io.BytesIO(pdf)).pages
        if len(sidor) != 1:
            raise UserError("Fullmakten får inte plats på en sida och kan inte skickas för signering.")
        hojd = float(sidor[0].mediaBox.getHeight())
        lagen = []

        def besok(text, cm, tm, font, storlek):
            if text.strip() == "Underskrift":
                lagen.append(tm[4] * cm[1] + tm[5] * cm[3] + cm[5])

        sidor[0].extract_text(visitor_text=besok)
        if not lagen:
            raise UserError("Hittar inte underskriftsraderna i blanketten. Kontakta den som sköter systemet.")
        return (hojd - lagen[0]) / hojd * 100 + FORSTA_RADEN

    def action_skicka_signering(self):
        self.ensure_one()
        self.check_access("write")
        if self.state == "aterkallad":
            raise UserError("Fullmakten är återkallad.")
        if self.sign_request_id.sudo().state == "0_sent":
            raise UserError("Signering pågår redan. Avbryt den först.")
        if self.typ == "engang" and self.stamma_id.state == "stangd":
            raise UserError("Stämman är stängd.")
        alla = self.medlem_id.partner_ids.sorted(lambda p: p.name or "")
        if len(alla) > MAX_AGARE:
            raise UserError(f"Signering online klarar högst {MAX_AGARE} ägare. Skriv under på papper.")
        kvar = self._ej_underskrivna()
        mottagare = kvar.filtered("email")
        if not mottagare:
            raise UserError("Ingen av ägarna som ska skriva under har e-post.")

        pdf = self._signeringsdokument()
        topp = self._forsta_radens_lage(pdf)
        falt = self.env.ref("sign_oca.sign_field_signature")
        data, undertecknare = {}, []
        for nr, agare in enumerate(alla, start=1):
            if agare not in mottagare:
                continue
            roll = self.env.ref(f"gsf_stamma_sign.role_agare_{nr}")
            data[nr] = {
                "id": nr, "tabindex": nr, "field_id": falt.id, "field_type": "signature",
                "name": f"Underskrift {agare.name}", "role_id": roll.id, "page": 1,
                "position_x": FALT_X, "position_y": topp + (nr - 1) * RADAVSTAND,
                "width": FALT_BREDD, "height": FALT_HOJD,
                "required": True, "value": False, "default_value": False, "placeholder": "",
            }
            undertecknare.append((0, 0, {"partner_id": agare.id, "role_id": roll.id}))

        vad = "Engångsfullmakt" if self.typ == "engang" else "Stående fullmakt"
        # sudo: funktionären behöver ingen behörighet i signeringsappen.
        begaran = self.env["sign.oca.request"].sudo().create({
            "name": f"{vad} {self.medlem_id._blankett_fastigheter()} till {self.ombud_id.name}",
            "data": base64.b64encode(pdf),
            "record_ref": f"{self._name},{self.id}",
            "signatory_data": data,
            "signer_ids": undertecknare,
        })
        self.sign_request_id = begaran
        begaran.action_send()
        self.message_post(body=f"Skickad för signering till {', '.join(mottagare.mapped('name'))}.")
        return True

    def action_avbryt_signering(self):
        self.check_access("write")
        for rec in self:
            begaran = rec.sign_request_id.sudo()
            if begaran.state != "0_sent":
                continue
            if begaran.signed_count:
                # Underskrifterna som redan gjorts ska finnas kvar att visa upp.
                rec._bifoga_signerat(begaran)
            begaran.cancel()
            rec.message_post(body="Signeringen avbröts.")
        return True

    def _bifoga_signerat(self, begaran):
        """Spara dokumentet med underskrifterna på fullmakten, en gång per begäran."""
        self.ensure_one()
        namn = f"{begaran.name} (signering {begaran.id}).pdf"
        fil = self.sudo().attachment_ids.filtered(lambda a: a.name == namn)
        if not fil:
            fil = self.env["ir.attachment"].sudo().create({
                "name": namn, "datas": begaran.data, "mimetype": "application/pdf",
                "res_model": self._name, "res_id": self.id,
            })
            self.sudo().attachment_ids = [(4, fil.id)]
        return fil[:1]

    def _signerad_digitalt(self, signer):
        self.ensure_one()
        partner = signer.partner_id
        self.write({
            "signer_ids": [(4, partner.id)],
            "digitalt_signerat_ids": [(4, partner.id)],
        })
        if signer.request_id.state == "2_signed":
            self._bifoga_signerat(signer.request_id)
        self.message_post(body=f"{partner.name} har skrivit under digitalt.", author_id=partner.id)

    def write(self, vals):
        andras = self.browse()
        for rec in self:
            for namn in I_DOKUMENTET:
                if namn not in vals:
                    continue
                falt = rec._fields[namn]
                gammalt = rec[namn].id if falt.type == "many2one" else rec[namn]
                if falt.convert_to_cache(vals[namn], rec) != falt.convert_to_cache(gammalt, rec):
                    andras |= rec
        if andras.sudo().filtered("digitalt_signerat_ids"):
            raise UserError(
                "Fullmakten är redan underskriven digitalt och kan inte ändras. "
                "Återkalla den och gör en ny."
            )
        aterkallas = vals.get("state") == "aterkallad" or vals.get("date_revoked")
        stoppa = self if aterkallas or vals.get("granskning_orsak") == "agarbyte" else andras
        if stoppa:
            stoppa.action_avbryt_signering()
        return super().write(vals)
