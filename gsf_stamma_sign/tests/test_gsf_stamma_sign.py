import base64
import io
from unittest.mock import patch

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged

# 1x1 genomskinlig PNG
BILD = ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGA"
        "WjR9awAAAABJRU5ErkJggg==")


def _blankett():
    paket = io.BytesIO()
    duk = canvas.Canvas(paket, pagesize=A4)
    duk.drawString(105, 498, "Underskrift")
    duk.save()
    return paket.getvalue()


@tagged("post_install", "-at_install")
class TestSignering(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.funk = new_test_user(cls.env, login="sign_funk", groups="base.group_user,gsf_stamma.group_funktionar")
        P = cls.env["res.partner"]
        cls.anna = P.create({"name": "Anna Test", "email": "anna@example.test"})
        cls.bo = P.create({"name": "Bo Test", "email": "bo@example.test"})
        cls.cia = P.create({"name": "Cia Test"})
        cls.ombud = P.create({"name": "Olle Ombud"})
        fastighet = cls.env["property.property"].create({"name": "TEST 9:1", "code": "TEST 9:1", "gsf_andelstal": 1.0})
        cls.medlem = cls.env["gsf.medlem"].create(
            {"property_ids": [(6, 0, fastighet.ids)], "partner_ids": [(6, 0, (cls.anna | cls.bo | cls.cia).ids)]}
        )
        cls.stamma = cls.env["gsf.stamma"].create({"name": "Signstämma", "date": "2099-06-27"})

    def setUp(self):
        super().setUp()
        patcher = patch.object(
            type(self.env["gsf.fullmakt"]), "_signeringsdokument", lambda rec: _blankett()
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.fm = self.env["gsf.fullmakt"].create(
            {"medlem_id": self.medlem.id, "ombud_id": self.ombud.id, "stamma_id": self.stamma.id}
        )

    def _skicka(self):
        self.fm.with_user(self.funk).action_skicka_signering()
        return self.fm.sign_request_id

    def _skriv_under(self, partner):
        begaran = self.fm.sign_request_id
        signer = begaran.signer_ids.filtered(lambda s: s.partner_id == partner)
        nyckel = next(k for k, v in begaran.signatory_data.items() if v["role_id"] == signer.role_id.id)
        signer.with_user(self.env.ref("base.public_user")).sudo().action_sign({nyckel: {"value": BILD}})

    def test_skickar_till_agare_med_epost(self):
        begaran = self._skicka()
        self.assertEqual(begaran.state, "0_sent")
        self.assertEqual(begaran.signer_ids.partner_id, self.anna | self.bo)
        rader = sorted(begaran.signatory_data.values(), key=lambda v: v["position_y"])
        self.assertEqual([v["name"] for v in rader], ["Underskrift Anna Test", "Underskrift Bo Test"])
        self.assertIn("Cia Test", self.fm.signering_status)
        mejl = self.env["mail.mail"].sudo().search([("recipient_ids", "in", self.anna.ids)])
        self.assertIn(f"/sign_oca/document/", mejl.body_html)
        self.assertIn("Läs och skriv under", mejl.body_html)

    def test_underskrifter_fors_over(self):
        self.assertEqual(self.fm.state, "granskas")
        self._skicka()
        self._skriv_under(self.anna)
        self.assertEqual(self.fm.signer_ids, self.anna)
        self.assertFalse(self.fm.attachment_ids)
        self._skriv_under(self.bo)
        self.assertEqual(self.fm.signer_ids, self.anna | self.bo)
        self.assertEqual(self.fm.sign_request_id.state, "2_signed")
        self.assertEqual(len(self.fm.attachment_ids), 1)
        self.assertTrue(base64.b64decode(self.fm.attachment_ids.datas).startswith(b"%PDF"))
        # Cia har inte skrivit under, så den ska fortfarande granskas.
        self.assertEqual(self.fm.state, "granskas")
        self.fm.signer_ids = [(4, self.cia.id)]
        self.assertEqual(self.fm.state, "aktiv")

    def test_underskriven_kan_inte_andras(self):
        self._skicka()
        self._skriv_under(self.anna)
        with self.assertRaises(UserError):
            self.fm.write({"ombud_id": self.cia.id})
        self.fm.write({"ombud_id": self.ombud.id})

    def test_andring_avbryter_oppen_signering(self):
        begaran = self._skicka()
        annan = self.env["res.partner"].create({"name": "Annat Ombud"})
        self.fm.with_user(self.funk).write({"ombud_id": annan.id})
        self.assertEqual(begaran.state, "3_cancel")

    def test_aterkallad_kan_inte_skrivas_under(self):
        begaran = self._skicka()
        self.fm.with_user(self.funk).action_aterkalla()
        self.assertEqual(begaran.state, "3_cancel")
        with self.assertRaises(ValidationError):
            self._skriv_under(self.anna)

    def test_ingen_med_epost(self):
        (self.anna | self.bo).email = False
        with self.assertRaises(UserError):
            self._skicka()
