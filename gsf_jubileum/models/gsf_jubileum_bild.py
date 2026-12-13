import base64
import io
import logging

import numpy as np
from PIL import Image, ImageFilter

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


def _lmv_filter(img: Image.Image) -> Image.Image:
    """LMV-stil: beige bakgrund, blått vatten/pin, skärpta röda gränser."""
    arr = np.array(img.convert("RGB")).astype(np.float32)

    is_green = (
        (arr[..., 1] > arr[..., 0] * 1.04) &
        (arr[..., 1] > arr[..., 2] * 1.04) &
        (arr[..., 1] > 100)
    )
    is_red = (
        (arr[..., 0] > arr[..., 1] * 1.4) &
        (arr[..., 0] > arr[..., 2] * 1.4) &
        (arr[..., 0] > 130)
    )

    beige = np.array([242.0, 232.0, 210.0])
    out = arr.copy()
    out[is_green] = beige * 0.95 + arr[is_green] * 0.05
    out[is_red, 0] = np.clip(arr[is_red, 0] * 1.15, 0, 220)
    out[is_red, 1] = np.clip(arr[is_red, 1] * 0.55, 0, 100)
    out[is_red, 2] = np.clip(arr[is_red, 2] * 0.55, 0, 100)

    # Pappersstruktur
    h, w = arr.shape[:2]
    rng = np.random.default_rng(42)
    base = rng.random((h // 8, w // 8)).astype(np.float32)
    tex = np.array(
        Image.fromarray((base * 255).astype(np.uint8), "L").resize((w, h), Image.BILINEAR)
    ).astype(np.float32) / 255.0
    out = np.clip(out, 0, 255).astype(np.uint8).astype(np.float32)
    out[..., :3] *= (1 + (tex - 0.5) * 0.14)[..., np.newaxis]

    # Korn
    noise = np.random.default_rng(7).standard_normal((h, w)).astype(np.float32) * 8
    out[..., :3] += noise[..., np.newaxis]

    result = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")
    return result.filter(ImageFilter.UnsharpMask(radius=1, percent=80, threshold=2))


class GsfJubileumBild(models.Model):
    _name = "gsf.jubileum.bild"
    _description = "GSF Jubileum — Bild"
    _order = "sequence, id"

    fastighet_id = fields.Many2one(
        "gsf.jubileum.fastighet",
        string="Fastighet",
        required=True,
        ondelete="cascade",
        index=True,
    )
    sequence = fields.Integer(default=10)
    bildtyp_id = fields.Many2one(
        "gsf.jubileum.bildtyp",
        string="Bildtyp",
        ondelete="set null",
    )
    bild = fields.Binary(string="Bild (original)", attachment=True)
    filnamn = fields.Char(string="Filnamn")
    bild_lmv = fields.Binary(string="Bild (LMV)", attachment=True)
    filnamn_lmv = fields.Char(string="Filnamn LMV")
    bildtext = fields.Char(
        string="Bildtext",
        help="Bildtext som används i jubileumsskriften.",
    )
    kommentar = fields.Char(
        string="Intern kommentar",
        help="Redaktörens interna notat — syns ej i publikationen.",
    )
    godkand = fields.Boolean(string="Godkänd för publicering", default=False)
    lmv_konverterad = fields.Boolean(string="LMV-konverterad", default=False, readonly=True)
    is_fastighetskarta = fields.Boolean(
        string="Är fastighetskarta",
        compute="_compute_is_fastighetskarta",
    )

    @api.depends("bildtyp_id", "bildtyp_id.name")
    def _compute_is_fastighetskarta(self):
        for rec in self:
            rec.is_fastighetskarta = bool(rec.bildtyp_id and rec.bildtyp_id.name == "Fastighetskarta")

    def action_konvertera_lmv(self):
        for rec in self:
            if not rec.bild:
                raise UserError(_("Ingen bild uppladdad."))
            try:
                raw = base64.b64decode(rec.bild)
                img = Image.open(io.BytesIO(raw))
                result = _lmv_filter(img)
                buf = io.BytesIO()
                result.save(buf, format="PNG")
                rec.write({
                    "bild_lmv": base64.b64encode(buf.getvalue()),
                    "filnamn_lmv": (rec.filnamn or "bild").rsplit(".", 1)[0] + "-lmv.png",
                    "lmv_konverterad": True,
                })
            except Exception as exc:
                _logger.error("LMV-konvertering misslyckades för bild %s: %s", rec.id, exc)
                raise UserError(_("Konvertering misslyckades: %s") % exc)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {"title": _("Klart"), "message": _("LMV-filter applicerat."), "type": "success"},
        }
