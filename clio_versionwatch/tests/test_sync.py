import json
import tempfile

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase

LEDGER = {
    "items": {"update:Ollama": {
        "title": "Ollama: 1 → 2", "service": "Ollama", "category": "uppgradering", "severity": "låg",
        "status": "open", "first_seen": "2026-12-20", "last_seen": "2026-12-27", "resolved_on": "",
        "action": "Uppgradera", "notes": []}},
    "runs": [{"date": "2026-12-27", "services": 13, "failed_checks": 0, "open": 1,
              "watching": 0, "found": 1, "resolved": 0}],
}


class TestSync(TransactionCase):

    def setUp(self):
        super().setUp()
        handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        handle.close()
        self.path = handle.name
        self.env["ir.config_parameter"].sudo().set_param("clio_versionwatch.ledger_path", self.path)
        self.Item = self.env["clio.versionwatch.item"]

    def _write(self, ledger):
        with open(self.path, "w", encoding="utf-8") as handle:
            json.dump(ledger, handle)

    def test_sync_twice_updates_the_same_records(self):
        self._write(LEDGER)
        self.Item.action_sync()
        item = dict(LEDGER["items"]["update:Ollama"], status="resolved", resolved_on="2026-12-28",
                    notes=[{"date": "2026-12-28", "text": "uppgraderad"}])
        self._write({"items": {"update:Ollama": item}, "runs": LEDGER["runs"]})
        self.Item.action_sync()
        records = self.Item.search([("item_key", "=", "update:Ollama")])
        self.assertEqual(len(records), 1)
        self.assertEqual((records.status, records.days_open), ("resolved", 8))
        self.assertIn("uppgraderad", records.note_log)
        self.assertEqual(self.env["clio.versionwatch.run"].search_count([("date", "=", "2026-12-27")]), 1)

    def test_broken_file_raises(self):
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write("{trasig")
        with self.assertRaises(UserError):
            self.Item.action_sync()
