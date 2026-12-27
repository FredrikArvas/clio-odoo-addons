from odoo import api, fields, models


class ClioVersionwatchRun(models.Model):
    """Ett dygns körning: underlaget för statistiken över bevakat, hittat och löst."""

    _name        = "clio.versionwatch.run"
    _description = "Versionsbevakning — körning"
    _order       = "date desc"
    _rec_name    = "date"

    date          = fields.Date("Datum", required=True, index=True)
    services      = fields.Integer("Bevakade tjänster", aggregator="max")
    failed_checks = fields.Integer("Misslyckade kontroller")
    open_count    = fields.Integer("Öppna", aggregator="max")
    watching      = fields.Integer("Bevakas", aggregator="max")
    found         = fields.Integer("Hittade")
    resolved      = fields.Integer("Lösta")

    _unique_date = models.Constraint("unique(date)", "En körning per dygn.")

    @api.model
    def _sync_runs(self, runs):
        existing = {rec.date: rec for rec in self.search([])}
        for run in runs:
            day = fields.Date.to_date(run["date"])
            values = {"date": day, "services": run["services"], "failed_checks": run["failed_checks"],
                      "open_count": run["open"], "watching": run["watching"],
                      "found": run["found"], "resolved": run["resolved"]}
            if day in existing:
                existing[day].write(values)
            else:
                self.create(values)
