from odoo import api, fields, models
from odoo.exceptions import ValidationError


class PropertyStakeholder(models.Model):
    _inherit = "property.stakeholder"

    # Float i stället för Integer så att t.ex. 1/3 kan lagras exakt.
    percentage = fields.Float(string="Andel (%)", digits=(5, 2))
    date_from = fields.Date(string="Förvärv", index=True)
    date_to = fields.Date(string="Försäljning", index=True)
    date_from_precision = fields.Selection(
        [("exact", "Verifierad"), ("approx", "Gissad"), ("interval", "Intervall (mellan två listor)")],
        string="Förvärv, status",
    )
    date_to_precision = fields.Selection(
        [("exact", "Verifierad"), ("approx", "Gissad"), ("interval", "Intervall (mellan två listor)")],
        string="Försäljning, status",
    )
    date_from_earliest = fields.Date(
        string="Förvärv tidigast",
        help="Vid intervall: senaste lista där ägaren ännu inte fanns.",
    )
    date_to_latest = fields.Date(
        string="Försäljning senast",
        help="Vid intervall: första lista där ägaren inte längre fanns.",
    )
    source = fields.Selection(
        [
            ("lagfart", "Lagfart / Lantmäteriet"),
            ("overlatelse", "Överlåtelser (Real Fastighetssystem)"),
            ("snapshot", "Medlemsregister (ögonblicksbild)"),
            ("changelog", "Ändringslogg"),
            ("manual", "Manuell"),
        ],
        string="Källa",
    )
    source_ref = fields.Char(string="Källhänvisning")

    @api.constrains("date_from", "date_to")
    def _check_dates(self):
        for rec in self:
            if rec.date_from and rec.date_to and rec.date_to < rec.date_from:
                raise ValidationError("Försäljningsdatum kan inte vara före förvärvsdatum.")
