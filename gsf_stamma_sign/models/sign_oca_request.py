import io

from markupsafe import Markup
from reportlab.pdfgen import canvas

from odoo import fields, models
from odoo.exceptions import ValidationError
from odoo.tools.pdf import PdfReader


class SignOcaRequest(models.Model):
    _inherit = "sign.oca.request"

    def _gsf_fullmakt(self):
        self.ensure_one()
        post = self.sudo().record_ref
        if post and post._name == "gsf.fullmakt":
            return post.sudo()
        return self.env["gsf.fullmakt"]

    def _gsf_mejla(self, signer, mall, amne, bilagor=None):
        body = self.env["ir.qweb"]._render(
            mall,
            {"signer": signer, "lank": f"{signer.get_base_url()}{signer.access_url}"},
            minimal_qcontext=True,
        )
        self.env["mail.thread"].message_notify(
            body=Markup(body),
            subject=amne,
            partner_ids=signer.partner_id.ids,
            email_from=self.company_id.email_formatted or None,
            subtype_id=self.env.ref("mail.mt_comment").id,
            mail_auto_delete=False,
            email_layout_xmlid="mail.mail_notification_light",
            attachment_ids=bilagor or [],
        )

    def action_send(self, sign_now=False, message=""):
        self.ensure_one()
        if not self._gsf_fullmakt():
            return super().action_send(sign_now=sign_now, message=message)
        if self.state != "1_draft":
            return
        self._set_action_log("validate")
        self.state = "0_sent"
        for signer in self.signer_ids:
            signer._portal_ensure_token()
            self._gsf_mejla(signer, "gsf_stamma_sign.mail_signera", f"Skriv under: {self.name}")

    def action_send_signed_request(self):
        """Fullmakter skickar alltid en kopia när alla skrivit under."""
        self.ensure_one()
        fullmakt = self._gsf_fullmakt()
        if not fullmakt:
            return super().action_send_signed_request()
        if self.state != "2_signed":
            return
        fil = fullmakt._bifoga_signerat(self)
        for signer in self.signer_ids:
            self._gsf_mejla(signer, "gsf_stamma_sign.mail_signerat", f"Underskriven: {self.name}", fil.ids)


class SignOcaRequestSigner(models.Model):
    _inherit = "sign.oca.request.signer"

    def action_sign(self, items, access_token=False, latitude=False, longitude=False):
        fullmakt = self.request_id._gsf_fullmakt()
        if fullmakt and fullmakt.state == "aterkallad":
            raise ValidationError("Fullmakten är återkallad och kan inte skrivas under.")
        res = super().action_sign(
            items, access_token=access_token, latitude=latitude, longitude=longitude
        )
        if fullmakt:
            fullmakt._signerad_digitalt(self.sudo())
        return res

    def _get_pdf_page(self, item, box):
        """Skriv dagens datum till höger om underskriften på fullmakter."""
        sida = super()._get_pdf_page(item, box)
        if not sida or item["field_type"] != "signature" or not self.request_id._gsf_fullmakt():
            return sida
        bredd, hojd = float(box.getWidth()), float(box.getHeight())
        paket = io.BytesIO()
        duk = canvas.Canvas(paket, pagesize=(bredd, hojd))
        duk.setFont("Helvetica", 7)
        datum = fields.Date.context_today(self.with_context(tz="Europe/Stockholm"))
        duk.drawString(
            (item["position_x"] + item["width"] + 0.8) / 100 * bredd,
            (100 - item["position_y"] - item["height"]) / 100 * hojd + 3,
            f"Signerad {datum}",
        )
        duk.save()
        paket.seek(0)
        sida.mergePage(PdfReader(paket).pages[0])
        return sida
