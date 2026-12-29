"""Utskrivbar fullmaktsblankett.

Underskriftsraderna ska ligga på samma ställe oavsett vem blanketten skrivs ut för,
så att e-signering senare kan placera sina fält på fasta positioner.
"""
import base64

from odoo import fields, models
from odoo.tools import file_open

# Raderna på den gamla pappersblanketten.
ANTAL_RADER = 6


def _logga():
    with file_open("gsf_stamma/static/src/img/gsf_logo.png", "rb") as fil:
        return "data:image/png;base64," + base64.b64encode(fil.read()).decode()


class GsfMedlem(models.Model):
    _inherit = "gsf.medlem"

    def _blankett_logga(self):
        return _logga()

    def _blankett_stamma(self):
        """Närmast kommande stämma som inte är stängd, annars tom post."""
        return self.env["gsf.stamma"].search(
            [("state", "!=", "stangd"), ("date", ">=", fields.Date.context_today(self))],
            order="date, id", limit=1,
        )

    def _blankett_rader(self):
        self.ensure_one()
        namn = sorted(p.name or "" for p in self.partner_ids)
        return namn + [""] * (ANTAL_RADER - len(namn))

    def _blankett_fastigheter(self):
        self.ensure_one()
        return ", ".join(sorted(p.code or p.name or "" for p in self.property_ids))


class GsfStamma(models.Model):
    _inherit = "gsf.stamma"

    def _blankett_logga(self):
        return _logga()

    def _blankett_tomma_rader(self):
        return [""] * ANTAL_RADER
