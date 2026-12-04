from odoo import fields, models


class GsfJubileumHandelse(models.Model):
    _name = "gsf.jubileum.handelse"
    _description = "GSF Jubileum — Historisk händelse"
    _order = "ar desc, period"
    _rec_name = "rubrik"

    ar = fields.Integer(string="År", required=True)
    period = fields.Selection(
        [
            ("helar",  "Helår"),
            ("var",    "Vår"),
            ("sommar", "Sommar"),
            ("host",   "Höst"),
            ("vinter", "Vinter"),
        ],
        string="Period",
    )
    rubrik = fields.Char(string="Rubrik", required=True)
    text = fields.Text(string="Text (1–3 meningar)")
    kategori = fields.Selection(
        [
            ("sverige_varlden", "Sverige/Världen"),
            ("skargard_musko",  "Skärgård/Muskö"),
            ("guldboda",        "Guldboda"),
            ("natur_vader",     "Natur/Väder"),
            ("kultur_sport",    "Kultur/Sport"),
            ("vardag_teknik",   "Vardag/Teknik"),
        ],
        string="Kategori",
    )
    narhet = fields.Selection(
        [
            ("lokal",      "Lokal (Muskö/Guldboda/skärgården)"),
            ("nationell",  "Nationell"),
            ("global",     "Global"),
        ],
        string="Närhet",
        required=True,
    )
    paverkan = fields.Selection(
        [
            ("berorde_somrarna", "Berörde somrarna direkt"),
            ("bortom_horisonten", "Bortom horisonten"),
            ("okand",            "Okänd"),
        ],
        string="Påverkan",
        required=True,
        default="okand",
    )
    kalla = fields.Char(string="Källa/URL")
    verifierings_url = fields.Char(string="Verifierings-URL")
    verifierad = fields.Boolean(string="Verifierad", default=False)
    aktiv = fields.Boolean(string="Aktiv", default=True)
