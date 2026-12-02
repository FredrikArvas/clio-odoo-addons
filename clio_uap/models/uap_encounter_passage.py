from odoo import api, fields, models


def _format_position(seconds):
    """Sekunder → hh:mm:ss (tom sträng om position saknas)."""
    if seconds is None or seconds is False:
        return ""
    total = int(seconds)
    return "%02d:%02d:%02d" % (total // 3600, (total % 3600) // 60, total % 60)


class UapEncounterPassage(models.Model):
    """Var i en källa (podd, video, artikel) en incident berättas, och av vem.

    Länkar uap.encounter till clio.media.article med position, citat och talare.
    En artikel (t.ex. ett poddavsnitt) kan ha flera passager för olika encounters,
    och ett encounter kan ha passager i flera artiklar.

    Namnet skiljer sig medvetet från uap.source (källkatalogen) och
    uap.anomaly.source (anomalispårbarhet).
    """

    _name        = "uap.encounter.passage"
    _description = "UAP — Passage i källa (position, citat, talare)"
    _order       = "article_id, start_seconds, id"
    _rec_name    = "position_label"

    encounter_id = fields.Many2one(
        comodel_name="uap.encounter",
        string="Encounter",
        required=True,
        ondelete="cascade",
        index=True,
    )
    article_id = fields.Many2one(
        comodel_name="clio.media.article",
        string="Källdokument",
        required=True,
        ondelete="cascade",
        index=True,
    )
    start_seconds = fields.Integer(
        string="Start (s)",
        help="Position i ljud/video där berättelsen börjar. Tomt för textkällor.",
    )
    end_seconds = fields.Integer(string="Slut (s)")
    position_label = fields.Char(
        string="Position",
        compute="_compute_position_label",
        store=True,
    )
    quote = fields.Text(
        string="Citat",
        help="Utdrag som styrker att incidenten berättas här.",
    )
    speaker = fields.Char(
        string="Talare",
        help="Vem som berättar. Gissning från kontexten (ingen diarisering) om inget annat anges.",
    )
    source_role = fields.Selection(
        selection=[
            ("first_hand",  "Förstahand (vittnet berättar själv)"),
            ("second_hand", "Andrahand (återberättar)"),
            ("analysis",    "Analys / debatt"),
        ],
        string="Roll",
        required=True,
        default="first_hand",
        index=True,
    )
    created_by = fields.Selection(
        selection=[
            ("vigil",  "clio-vigil"),
            ("afu",    "AFU"),
            ("manual", "Manuellt"),
        ],
        string="Skapad av",
        required=True,
        default="manual",
    )
    confidence = fields.Float(
        string="Säkerhet",
        digits=(3, 2),
        help="Klassificerarens säkerhet 0–1.",
    )
    added_at = fields.Datetime(string="Tillagd", default=fields.Datetime.now)

    @api.depends("start_seconds", "end_seconds")
    def _compute_position_label(self):
        for rec in self:
            start = _format_position(rec.start_seconds) if rec.start_seconds else ""
            end = _format_position(rec.end_seconds) if rec.end_seconds else ""
            if start and end:
                rec.position_label = f"{start}–{end}"
            else:
                rec.position_label = start or end or "text"
