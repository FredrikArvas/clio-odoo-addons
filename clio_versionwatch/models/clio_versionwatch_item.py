import json
import logging
from datetime import date

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

DEFAULT_PATH = "/mnt/clio-tools/clio-versionwatch/data/goralista.json"
PATH_PARAM = "clio_versionwatch.ledger_path"
SEVERITY = {"hög": "high", "medel": "medium", "låg": "low"}


class ClioVersionwatchItem(models.Model):
    """En punkt på göralistan. Speglas från serverns JSON-fil; ändras inte för hand här."""

    _name        = "clio.versionwatch.item"
    _description = "Versionsbevakning — punkt"
    _inherit     = ["mail.thread"]
    _order       = "status, severity, first_seen"

    name        = fields.Char("Punkt", required=True)
    item_key    = fields.Char("Id", required=True, index=True)
    service     = fields.Char("Tjänst", index=True)
    category    = fields.Selection([
        ("säkerhet", "Säkerhet"), ("uppgradering", "Uppgradering"), ("beroenden", "Beroenden"),
        ("drift", "Drift"), ("bevakning", "Bevakning")], "Kategori")
    severity    = fields.Selection(
        [("high", "Hög"), ("medium", "Medel"), ("low", "Låg")], "Allvarlighet")
    status      = fields.Selection(
        [("open", "Öppen"), ("watching", "Bevakas"), ("resolved", "Löst")], "Status", index=True)
    first_seen  = fields.Date("Hittad")
    last_seen   = fields.Date("Senast sedd")
    resolved_on = fields.Date("Löst")
    days_open   = fields.Integer("Dagar öppen", aggregator="avg")
    action_text = fields.Char("Föreslagen åtgärd")
    note_log    = fields.Text("Noteringar")
    url         = fields.Char("Länk")

    _unique_item_key = models.Constraint("unique(item_key)", "Punktens id måste vara unikt.")

    @api.model
    def action_sync(self):
        """Läs göralistan och uppdatera punkter och körningar. Körs av cron och från listvyn."""
        ledger = self._read_ledger()
        existing = {rec.item_key: rec for rec in self.search([])}
        new_values = []
        for key, item in ledger.get("items", {}).items():
            values = self._values(key, item)
            record = existing.get(key)
            if record:
                record.with_context(tracking_disable=True).write(values)
            else:
                new_values.append(values)
        # Ingen "skapad"-rad i chattern för varje importerad punkt.
        self.with_context(mail_create_nolog=True, tracking_disable=True).create(new_values)
        self.env["clio.versionwatch.run"]._sync_runs(ledger.get("runs", []))
        return True

    @api.model
    def _read_ledger(self):
        path = self.env["ir.config_parameter"].sudo().get_param(PATH_PARAM, DEFAULT_PATH)
        try:
            with open(path, encoding="utf-8") as handle:
                return json.load(handle)
        except (OSError, ValueError) as exc:
            _logger.warning("Kunde inte läsa göralistan %s: %s", path, exc)
            raise UserError("Göralistan kunde inte läsas. Se serverloggen.") from exc

    @api.model
    def _values(self, key, item):
        first = date.fromisoformat(item["first_seen"])
        end = date.fromisoformat(item["resolved_on"]) if item.get("resolved_on") else fields.Date.today()
        notes = "\n".join(f"{n['date']}: {n['text']}" for n in item.get("notes", []))
        return {
            "item_key": key, "name": item["title"], "service": item.get("service"),
            "category": item.get("category"), "severity": SEVERITY.get(item.get("severity"), "low"),
            "status": item["status"], "first_seen": item["first_seen"],
            "last_seen": item.get("last_seen") or False, "resolved_on": item.get("resolved_on") or False,
            "days_open": max((end - first).days, 0), "action_text": item.get("action"),
            "note_log": notes or False, "url": item.get("url") or False,
        }
