import base64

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
