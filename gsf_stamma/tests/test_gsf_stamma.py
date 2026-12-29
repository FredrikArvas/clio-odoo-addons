import base64
import io

import openpyxl

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestGsfStamma(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        funktionar = "base.group_user,gsf_stamma.group_funktionar"
        cls.funk = new_test_user(cls.env, login="test_funk", groups=funktionar)
        cls.funk2 = new_test_user(cls.env, login="test_funk2", groups=funktionar)
        cls.vanlig = new_test_user(cls.env, login="test_vanlig", groups="base.group_user")
        cls.agare = cls.env["res.partner"].create({"name": "Test Ägare"})
        cls.ombud = cls.env["res.partner"].create({"name": "Test Ombud"})
        cls.fastighet = cls.env["property.property"].create(
            {"name": "TEST 1:1", "code": "TEST 1:1", "gsf_andelstal": 1.0}
        )
        cls.medlem = cls.env["gsf.medlem"].create(
            {"property_ids": [(6, 0, cls.fastighet.ids)], "partner_ids": [(6, 0, cls.agare.ids)]}
        )
        cls.stamma = cls.env["gsf.stamma"].create({"name": "Teststämma", "date": "2027-06-27"})

    def _fullmakt_vals(self, **extra):
        vals = {"medlem_id": self.medlem.id, "ombud_id": self.ombud.id, "stamma_id": self.stamma.id}
        vals.update(extra)
        return vals

    def test_andelstal_skyddat(self):
        with self.assertRaises(AccessError):
            self.fastighet.with_user(self.vanlig).write({"gsf_andelstal": 5.0})
        with self.assertRaises(AccessError):
            self.env["property.property"].with_user(self.vanlig).create(
                {"name": "TEST 1:2", "gsf_andelstal": 2.0}
            )
        self.fastighet.with_user(self.funk).write({"gsf_andelstal": 3.0})
        self.assertEqual(self.medlem.andelstal, 3.0)

    def test_vanlig_anvandare_far_andra_annat_pa_fastigheten(self):
        self.fastighet.with_user(self.vanlig).write({"city": "Muskö"})
        self.assertEqual(self.fastighet.city, "Muskö")

    def test_personuppgifter_stangda(self):
        for model in ("gsf.medlem", "gsf.stamma", "gsf.stamma.rad", "gsf.fullmakt"):
            with self.assertRaises(AccessError):
                self.env[model].with_user(self.vanlig).search([])

    def test_engangsfullmakt_kraver_stamma(self):
        with self.assertRaises(ValidationError):
            self.env["gsf.fullmakt"].create(self._fullmakt_vals(stamma_id=False))
        self.env["gsf.fullmakt"].create(self._fullmakt_vals(stamma_id=False, typ="staende"))

    def test_skannad_fil(self):
        # Som i webbklienten: filen laddas upp först, utan res_id, och knyts sedan.
        fil = self.env["ir.attachment"].with_user(self.funk).create({
            "name": "fullmakt.pdf",
            "datas": base64.b64encode(b"%PDF-1.4 test"),
            "res_model": "gsf.fullmakt",
            "res_id": 0,
        })
        fullmakt = self.env["gsf.fullmakt"].with_user(self.funk).create(
            self._fullmakt_vals(attachment_ids=[(6, 0, fil.ids)])
        )
        self.assertEqual(fil.sudo().res_id, fullmakt.id)
        self.env.invalidate_all()
        self.assertTrue(fil.with_user(self.funk2).datas)
        self.env.invalidate_all()
        with self.assertRaises(AccessError):
            fil.with_user(self.vanlig).read(["datas"])

    def test_funktionar_kan_inte_radera(self):
        fullmakt = self.env["gsf.fullmakt"].create(self._fullmakt_vals())
        with self.assertRaises(AccessError):
            fullmakt.with_user(self.funk).unlink()

    def _rad(self, medlem):
        return self.stamma.rad_ids.filtered(lambda r: r.medlem_id == medlem)

    def _agarbyte(self):
        """Som synken gör: avsluta medlemmen, skapa en ny och ändra andelstalet."""
        self.medlem.write({"active": False, "date_to": "2027-05-01"})
        self.fastighet.write({"gsf_andelstal": 2.5})
        ny_agare = self.env["res.partner"].create({"name": "Test Köpare"})
        return self.env["gsf.medlem"].create(
            {"property_ids": [(6, 0, self.fastighet.ids)], "partner_ids": [(6, 0, ny_agare.ids)]}
        )

    def test_skapa_rostlangd(self):
        stamma = self.stamma.with_user(self.funk)
        stamma.action_skapa_rostlangd()
        aktiva = self.env["gsf.medlem"].search([])
        self.assertEqual(self.stamma.rad_ids.medlem_id, aktiva)
        rad = self._rad(self.medlem)
        self.assertEqual(rad.property_ids, self.fastighet)
        self.assertEqual(rad.partner_ids, self.agare)
        self.assertEqual(rad.andelstal, 1.0)

        rad.with_user(self.funk).write({"sparrad": True})
        stamma.action_skapa_rostlangd()
        self.assertEqual(len(self.stamma.rad_ids), len(aktiva))
        self.assertTrue(self._rad(self.medlem).sparrad)

    def test_agarbyte_fore_start_kommer_med(self):
        self.stamma.action_skapa_rostlangd()
        ny = self._agarbyte()
        self.stamma.with_user(self.funk).write({"state": "pagar"})
        self.assertFalse(self._rad(self.medlem))
        self.assertEqual(self._rad(ny).andelstal, 2.5)

    def test_start_utan_knapptryck_skapar_raderna(self):
        self.stamma.with_user(self.funk).write({"state": "pagar"})
        self.assertTrue(self._rad(self.medlem))

    def test_fryst_rostlangd_overlever_agarbyte(self):
        self.stamma.write({"state": "pagar"})
        antal = len(self.stamma.rad_ids)
        self._agarbyte()
        self.env.invalidate_all()
        rad = self._rad(self.medlem)
        self.assertEqual(len(self.stamma.rad_ids), antal)
        self.assertEqual(rad.partner_ids, self.agare)
        self.assertEqual(rad.andelstal, 1.0)
        self.stamma.write({"state": "stangd"})
        self.stamma.write({"state": "pagar"})
        self.assertEqual(self._rad(self.medlem).andelstal, 1.0)

    def test_fryst_rad(self):
        self.stamma.write({"state": "pagar"})
        rad = self._rad(self.medlem).with_user(self.funk)
        for vals in ({"andelstal": 9.0}, {"partner_ids": [(5, 0, 0)]}, {"property_ids": [(5, 0, 0)]}):
            with self.assertRaises(UserError):
                rad.write(vals)
        with self.assertRaises(UserError):
            rad.sudo().unlink()
        with self.assertRaises(UserError):
            self.stamma.with_user(self.funk).action_skapa_rostlangd()
        ny = self._agarbyte()
        with self.assertRaises(UserError):
            self.env["gsf.stamma.rad"].create({"stamma_id": self.stamma.id, "medlem_id": ny.id})
        rad.write({"narvaro": "sjalv", "sparrad": True})

    def test_statusbyten(self):
        with self.assertRaises(UserError):
            self.stamma.write({"state": "stangd"})
        with self.assertRaises(UserError):
            self.env["gsf.stamma"].create({"name": "X", "date": "2027-06-27", "state": "pagar"})
        # Felklick går att ångra så länge ingen närvaro är registrerad.
        self.stamma.write({"state": "pagar"})
        self.stamma.write({"state": "forberedelse"})
        self.stamma.write({"state": "pagar"})
        self._rad(self.medlem).write({"narvaro": "sjalv"})
        with self.assertRaises(UserError):
            self.stamma.write({"state": "forberedelse"})
        with self.assertRaises(UserError):
            self.stamma.unlink()

    def _fm(self, **extra):
        vals = self._fullmakt_vals(signer_ids=[(6, 0, self.agare.ids)])
        vals.update(extra)
        return self.env["gsf.fullmakt"].with_user(self.funk).create(vals)

    def _annan_medlem(self):
        agare = self.env["res.partner"].create({"name": "Test Granne"})
        fastighet = self.env["property.property"].create({"name": "TEST 2:1", "code": "TEST 2:1"})
        return self.env["gsf.medlem"].create(
            {"property_ids": [(6, 0, fastighet.ids)], "partner_ids": [(6, 0, agare.ids)]}
        ), agare

    def test_andra_uppdraget_for_samma_ombud_stoppas(self):
        medlem, agare = self._annan_medlem()
        self._fm()
        with self.assertRaises(ValidationError):
            self._fm(medlem_id=medlem.id, signer_ids=[(6, 0, agare.ids)])
        with self.assertRaises(ValidationError):
            self._fm(medlem_id=medlem.id, typ="staende", stamma_id=False, date_issued="2026-07-01")
        self.stamma.max_fullmakter = 2
        self._fm(medlem_id=medlem.id, signer_ids=[(6, 0, agare.ids)])

    def test_ombud_for_egen_medlem_raknas_inte(self):
        medlem, agare = self._annan_medlem()
        self._fm(ombud_id=agare.id)
        self._fm(medlem_id=medlem.id, ombud_id=agare.id, signer_ids=[(6, 0, [])])

    def test_ett_ombud_per_medlem(self):
        forsta = self._fm()
        annat = self.env["res.partner"].create({"name": "Test Ombud 2"})
        with self.assertRaises(ValidationError):
            self._fm(ombud_id=annat.id)
        forsta.action_aterkalla()
        self._fm(ombud_id=annat.id)

    def test_engang_gar_fore_staende(self):
        staende = self._fm(typ="staende", stamma_id=False, date_issued="2026-07-01")
        annat = self.env["res.partner"].create({"name": "Test Ombud 2"})
        engang = self._fm(ombud_id=annat.id)
        self.assertEqual(self.stamma._fullmakter()[self.medlem.id], engang)
        engang.action_aterkalla()
        self.assertEqual(self.stamma._fullmakter()[self.medlem.id], staende)

    def test_saknad_underskrift(self):
        make = self.env["res.partner"].create({"name": "Test Make"})
        self.medlem.partner_ids = [(4, make.id)]
        forsta = self._fm()
        self.assertEqual((forsta.state, forsta.granskning_orsak), ("granskas", "underskrift"))
        self.assertEqual(forsta.saknad_ids, make)
        andra = self._fm(signer_ids=[(6, 0, make.ids)])
        self.assertEqual((forsta.state, andra.state), ("aktiv", "aktiv"))
        andra.action_aterkalla()
        self.assertEqual(forsta.state, "granskas")
        forsta.action_godkann()
        self.assertEqual(forsta.state, "aktiv")

    def test_narvaro_genom_ombud(self):
        self.stamma.write({"state": "pagar"})
        rad = self._rad(self.medlem).with_user(self.funk)
        with self.assertRaises(ValidationError):
            rad.write({"narvaro": "ombud"})
        fm = self._fm()
        self.assertEqual(rad.fullmakt_ombud_id, self.ombud)
        rad.write({"narvaro": "ombud"})
        self.assertEqual(rad.fullmakt_id, fm)
        rad.write({"narvaro": "sjalv"})
        self.assertFalse(rad.fullmakt_id)
        self.assertEqual(fm.state, "aktiv")

    def test_aterkallelse_sparar_historik(self):
        fil = self.env["ir.attachment"].with_user(self.funk).create({
            "name": "f.pdf", "datas": base64.b64encode(b"%PDF-1.4"), "res_model": "gsf.fullmakt", "res_id": 0,
        })
        fm = self._fm(attachment_ids=[(6, 0, fil.ids)])
        self.stamma.write({"state": "pagar"})
        rad = self._rad(self.medlem)
        rad.write({"narvaro": "ombud"})
        fm.action_aterkalla()
        self.assertTrue(fm.date_revoked)
        self.assertEqual(fm.attachment_ids, fil)
        self.assertTrue(fil.exists())
        self.assertEqual(rad.narvaro, "franvarande")
        self.assertFalse(rad.fullmakt_id)

    def test_stangd_stamma_behaller_narvaron(self):
        fm = self._fm()
        self.stamma.write({"state": "pagar"})
        rad = self._rad(self.medlem)
        rad.write({"narvaro": "ombud"})
        self.stamma.write({"state": "stangd"})
        fm.action_aterkalla()
        self.assertEqual((rad.narvaro, rad.fullmakt_id), ("ombud", fm))

    def test_agarbyte_flaggar_staende(self):
        fm = self._fm(typ="staende", stamma_id=False, date_issued="2026-07-01")
        ny = self._agarbyte()
        self.assertEqual((fm.state, fm.granskning_orsak), ("granskas", "agarbyte"))
        # Den gamla får inte spärra ombudet för de nya ägarna.
        self._fm(medlem_id=ny.id, typ="staende", stamma_id=False, date_issued="2027-05-02",
                 signer_ids=[(6, 0, ny.partner_ids.ids)])

    def _checka_in(self, andelstal):
        """Skapar medlemmar med givna andelstal, startar stämman och checkar in dem."""
        medlemmar = self.env["gsf.medlem"]
        for i, tal in enumerate(andelstal):
            agare = self.env["res.partner"].create({"name": f"Röstare {i}"})
            fastighet = self.env["property.property"].create(
                {"name": f"TAK 1:{i}", "code": f"TAK 1:{i}", "street": f"Takvägen {i}", "gsf_andelstal": tal}
            )
            medlemmar |= self.env["gsf.medlem"].create(
                {"property_ids": [(6, 0, fastighet.ids)], "partner_ids": [(6, 0, agare.ids)]}
            )
        self.stamma.write({"state": "pagar"})
        rader = [self._rad(m) for m in medlemmar]
        for rad in rader:
            rad.with_user(self.funk).action_sjalv()
        return rader

    def test_tak_i_andelstal_men_inte_huvudtal(self):
        rader = self._checka_in([10, 1, 1, 1, 1, 1])
        stor, liten = rader[0], rader[1]
        self.assertEqual(self.stamma.andelstal_bas, 15)
        self.assertEqual((stor.rostetal_andel, liten.rostetal_andel), (3, 1))
        self.assertEqual((stor.rostetal_huvud, liten.rostetal_huvud), (1, 1))
        # Taket räknas en gång, på summan före kapning.
        self.assertEqual(self.stamma.summa_rostetal_andel, 8)

    def test_sparrade_utanfor_basen(self):
        rader = self._checka_in([10, 1, 1, 1, 1, 1, 100])
        rader[-1].with_user(self.funk).write({"sparrad": True})
        self.assertEqual(self.stamma.andelstal_bas, 15)
        self.assertEqual(rader[0].rostetal_andel, 3)
        self.assertEqual((rader[-1].rostetal_andel, rader[-1].rostetal_huvud), (0, 0))
        self.assertEqual(self.stamma.antal_narvarande, 7)
        self.assertEqual(self.stamma.antal_rostberattigade, 6)
        rader[1].action_franvarande()
        self.assertEqual(rader[0].rostetal_andel, 14 / 5)

    def test_excel_och_utskrift(self):
        self._checka_in([10, 1])
        data = self.stamma.with_user(self.funk)._rostlangd_xlsx()
        blad = openpyxl.load_workbook(io.BytesIO(data)).active
        rader = list(blad.iter_rows(values_only=True))
        self.assertEqual(rader[0][:7], (
            "Ägare", "Fastighet", "Belägenhetsadress", "Samm. röster",
            "Röstetal inkl. 20%-regeln", "Närvarande", "Fullmakt",
        ))
        self.assertEqual(len(rader) - 1, len(self.stamma.rad_ids))
        stor = next(r for r in rader if r[1] == "TAK 1:0")
        self.assertEqual((stor[2], stor[3], stor[5]), ("Takvägen 0", 1000, "Ja"))
        self.assertAlmostEqual(stor[4], 2.2 / 11)
        with self.assertRaises(AccessError):
            self.stamma.with_user(self.vanlig)._rostlangd_xlsx()
        html = self.env["ir.actions.report"]._render_qweb_html(
            "gsf_stamma.report_rostlangd", self.stamma.ids
        )[0]
        self.assertIn(b"TAK 1:0", html)

    def _blankett(self, ref, post):
        html, _typ = self.env["ir.actions.report"]._render_qweb_html(f"gsf_stamma.{ref}", post.ids)
        return html.decode()

    def test_blankett_ifylld(self):
        html = self._blankett("report_blankett_engang", self.medlem)
        self.assertIn("ENGÅNGSFULLMAKT", html)
        self.assertIn("TEST 1:1", html)
        self.assertIn("Test Ägare", html)
        html = self._blankett("report_blankett_staende", self.medlem)
        self.assertIn("STÅENDE FULLMAKT", html)
        self.assertIn("återkallas", html)

    def test_blankett_tom(self):
        html = self._blankett("report_blankett_engang_tom", self.stamma)
        self.assertIn("2027-06-27", html)
        self.assertNotIn("Test Ägare", html)
        self.assertIn("STÅENDE FULLMAKT", self._blankett("report_blankett_staende_tom", self.stamma))

    def test_blankett_rader(self):
        """Alltid sex underskriftsrader, fler bara om ägarna kräver det."""
        self.assertEqual(self.medlem._blankett_rader(), ["Test Ägare", "", "", "", "", ""])
        self.assertEqual(len(self.stamma._blankett_tomma_rader()), 6)
