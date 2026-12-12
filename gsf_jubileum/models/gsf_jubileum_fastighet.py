import json
import logging
import random
import re
import uuid

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class GsfJubileumFastighet(models.Model):
    _name = "gsf.jubileum.fastighet"
    _description = "GSF Jubileum — Berättelse"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "namn"
    _rec_name = "namn"

    _unik_token_unique = models.Constraint(
        "UNIQUE(unik_token)",
        "Token måste vara unikt per fastighet.",
    )

    property_id = fields.Many2one(
        "property.property",
        string="Fastighet",
        required=True,
        ondelete="restrict",
        index=True,
    )
    namn = fields.Char(
        string="Visningsnamn",
        compute="_compute_namn",
        store=True,
        readonly=False,
        index=True,
        help="Hämtas från fastighetens beteckning, kan skrivas över manuellt.",
    )
    partner_id = fields.Many2one(
        "res.partner",
        string="Kontaktperson",
        ondelete="set null",
    )
    email = fields.Char(
        string="E-post",
        compute="_compute_email",
        store=True,
        readonly=False,
        help="Hämtas från kontaktpersonen, kan skrivas över manuellt.",
    )
    unik_token = fields.Char(
        string="Token",
        default=lambda self: str(uuid.uuid4()),
        index=True,
        copy=False,
        readonly=True,
        help="UUID som används i chatt-länken. Genereras automatiskt.",
    )
    status = fields.Selection(
        [
            ("ej_kontaktad",            "Ej kontaktad"),
            ("inbjuden",                "Inbjuden"),
            ("paborjad",                "Påbörjad"),
            ("inlamnad",                "Inlämnad"),
            ("vantar_godkannande",      "Väntar godkännande"),
            ("godkand_for_publicering", "Godkänd för publicering"),
            ("vill_ej_publiceras",      "Vill ej publiceras"),
        ],
        string="Status",
        default="ej_kontaktad",
        required=True,
        index=True,
        tracking=True,
    )
    kanal = fields.Selection(
        [
            ("skriftligt",  "Skriftligt (mejl)"),
            ("samtal",      "Samtal med Fredrik"),
            ("clio_chatt",  "Clio-chatt (webbgränssnitt)"),
            ("ej_valt",     "Ej valt"),
        ],
        string="Kanal",
        default="ej_valt",
        tracking=True,
    )
    datum_inbjudan = fields.Date(string="Datum — inbjudan", copy=False)
    datum_inlamnad = fields.Date(string="Datum — inlämnad", copy=False)
    coaching_history = fields.Text(
        string="Chatthistorik (JSON)",
        copy=False,
        help="JSON-array [{role, content}] — sparas löpande under Clio-chatten.",
    )
    coaching_history_html = fields.Html(
        string="Konversationsvy",
        compute="_compute_coaching_history_html",
        sanitize=False,
    )
    anteckningar = fields.Text(
        string="Redaktörens anteckningar",
        help="Interna redaktörsnotat, syns ej för familjen.",
    )
    chatt_url = fields.Char(
        string="Länk till besökarformuläret",
        compute="_compute_chatt_url",
    )
    lasvy_url = fields.Char(
        string="Läsvy (redaktör)",
        compute="_compute_chatt_url",
    )
    svar_ids = fields.One2many("gsf.jubileum.svar", "fastighet_id", string="Svar")
    samtycke_ids = fields.One2many("gsf.jubileum.samtycke", "fastighet_id", string="Samtycke")
    bild_ids = fields.One2many("gsf.jubileum.bild", "fastighet_id", string="Bilder")

    # ── Saga (publiceringsversion) ──────────────────────────────────────────
    saga_status = fields.Selection(
        [
            ("ingen",          "Ingen saga"),
            ("utkast",         "Utkast"),
            ("skickad",        "Skickad för godkännande"),
            ("andring_onskad", "Ändring önskad"),
            ("godkand",        "Godkänd av familjen"),
        ],
        string="Sagastatus",
        default="ingen",
        required=True,
        copy=False,
        tracking=True,
    )
    saga_utkast = fields.Text(
        string="Sagautkast",
        copy=False,
        help="Redaktörens arbetsversion. Genereras av Clio och redigeras fritt.",
    )
    saga_publicerad = fields.Text(
        string="Saga (skickad till familjen)",
        copy=False,
        readonly=True,
        help="Den frusna version familjen ser och godkänner.",
    )
    saga_version = fields.Integer(string="Sagaversion", default=0, copy=False, readonly=True)
    saga_onskemal = fields.Text(string="Familjens ändringsönskemål", copy=False, readonly=True)
    saga_godkand_datum = fields.Datetime(string="Saga godkänd", copy=False, readonly=True)

    # ── Sagaparametrar ──────────────────────────────────────────────────────
    handelse_ids = fields.Many2many(
        "gsf.jubileum.handelse",
        string="Historiska händelser",
        domain="[('verifierad','=',True),('aktiv','=',True)]",
    )
    saga_ton = fields.Selection(
        [
            ("varm",        "Varm (standard)"),
            ("torr",        "Torr"),
            ("humoristisk", "Humoristisk"),
            ("hogtidlig",   "Högtidlig"),
        ],
        string="Ton",
        default="varm",
    )
    saga_langd = fields.Selection(
        [
            ("kort",  "Kort (~150 ord)"),
            ("medel", "Medel (~300 ord, standard)"),
            ("lang",  "Lång (~500 ord)"),
        ],
        string="Längd",
        default="medel",
    )
    saga_rost = fields.Selection(
        [
            ("familjen", "Familjens jag/vi (standard)"),
            ("neutral",  "Neutral berättare"),
        ],
        string="Röst",
        default="familjen",
    )
    saga_historik = fields.Selection(
        [
            ("av",              "Av (standard)"),
            ("eget_stycke",     "Eget stycke"),
            ("plats_i_varlden", "Plats i världen"),
        ],
        string="Historikläge",
        default="av",
    )

    @api.depends("coaching_history")
    def _compute_coaching_history_html(self):
        _WRAP = (
            '<div style="max-height:600px;overflow-y:auto;padding:12px;'
            'background:#f0f4f8;border-radius:8px;font-family:sans-serif;">'
        )
        for rec in self:
            raw = rec.coaching_history
            if not raw:
                rec.coaching_history_html = "<p><em>Ingen chatthistorik ännu.</em></p>"
                continue
            try:
                msgs = json.loads(raw)
            except Exception:
                rec.coaching_history_html = "<p><em>Ogiltig JSON i chatthistorik.</em></p>"
                continue
            parts = [_WRAP]
            for msg in msgs:
                role = msg.get("role", "")
                content = (
                    msg.get("content", "")
                    .replace("&", "&amp;")
                    .replace("<", "&lt;")
                    .replace(">", "&gt;")
                    .replace("\n", "<br/>")
                )
                if role == "user":
                    parts.append(
                        '<div style="display:flex;justify-content:flex-end;margin-bottom:8px;">'
                        '<div style="max-width:72%;background:#0d6efd;color:white;padding:8px 12px;'
                        'border-radius:12px 12px 2px 12px;font-size:13px;line-height:1.5;">'
                        '<div style="font-size:11px;font-weight:bold;margin-bottom:3px;opacity:0.8;">Familjen</div>'
                        f"{content}</div></div>"
                    )
                elif role == "assistant":
                    parts.append(
                        '<div style="display:flex;justify-content:flex-start;margin-bottom:8px;">'
                        '<div style="max-width:72%;background:#ffffff;border:1px solid #dee2e6;'
                        'color:#333;padding:8px 12px;border-radius:12px 12px 12px 2px;'
                        'font-size:13px;line-height:1.5;">'
                        '<div style="font-size:11px;font-weight:bold;margin-bottom:3px;color:#6c757d;">Clio</div>'
                        f"{content}</div></div>"
                    )
            parts.append("</div>")
            rec.coaching_history_html = "".join(parts)

    def action_foresla_handelser(self):
        self.ensure_one()
        years = set()
        if self.property_id and self.property_id.acquired_date:
            years.add(self.property_id.acquired_date.year)
        for svar in self.svar_ids:
            for m in re.findall(r"\b(19|20)\d{2}\b", svar.svar_text or ""):
                years.add(int(m))
        if years:
            low = min(years) - 2
            high = max(years) + 1
        else:
            low, high = 1944, 2024

        Handelse = self.env["gsf.jubileum.handelse"].sudo()
        candidates = Handelse.search([
            ("verifierad", "=", True),
            ("aktiv", "=", True),
            ("ar", ">=", low),
            ("ar", "<=", high),
        ])

        by_narhet = {"lokal": [], "nationell": [], "global": []}
        for h in candidates:
            by_narhet.get(h.narhet, by_narhet["global"]).append(h.id)

        valda = []
        for narhet, quota in [("lokal", 2), ("nationell", 2), ("global", 2)]:
            pool = by_narhet[narhet]
            valda.extend(random.sample(pool, min(quota, len(pool))))

        self.handelse_ids = [(6, 0, valda)]
        return self._notify(
            "Föreslagna händelser",
            f"{len(valda)} händelser föreslagna. Granska och justera.",
            "success",
        )

    def _notify(self, title, message, kind="info"):
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {"title": title, "message": message, "type": kind},
        }

    def action_generera_saga(self):
        import requests as _requests
        from ..fragor import FRAGOR

        self.ensure_one()
        svar_map = {s.fraga_nr: (s.svar_text or "").strip() for s in self.svar_ids}
        if not any(svar_map.values()):
            return self._notify("Inga svar", "Det finns inga svar att bygga en saga på.", "warning")

        samtycke = self.samtycke_ids[:1]
        if not samtycke or not samtycke.godkand_publicering:
            return self._notify(
                "Saknar samtycke",
                "Familjen har inte godkänt publicering — ingen saga genereras.",
                "warning",
            )

        icp = self.env["ir.config_parameter"].sudo()
        url = icp.get_param("gsf.bridge.url", "http://172.19.0.1:8090")
        secret = icp.get_param("gsf.bridge.secret")
        if not secret:
            raise ValueError("gsf.bridge.secret saknas i Odoo-konfigurationen")

        # Extrahera familjens egna repliker ur råintervjun för autentisk röst i sagan.
        MAX_EGNA_ORD = 4000
        egna_ord = ""
        if self.coaching_history:
            try:
                history = json.loads(self.coaching_history)
                user_msgs = [
                    m.get("content", "").strip()
                    for m in history
                    if m.get("role") == "user" and m.get("content", "").strip()
                ]
                joined = "\n---\n".join(user_msgs)
                if len(joined) > MAX_EGNA_ORD:
                    joined = joined[:MAX_EGNA_ORD] + "\n...[trunkerat]"
                egna_ord = joined
            except Exception:
                _logger.warning("coaching_history parse failed for %s", self.id)

        # Har familjen önskat ändringar skickas förra versionen + önskemålen med.
        payload = {
            "fastighet_token": self.unik_token,
            "namn": self.namn or "",
            "svar": svar_map,
            "fragor": FRAGOR,
            "samtycke_kommentar": samtycke.kommentar or "",
            "ton": self.saga_ton or "varm",
            "langd": self.saga_langd or "medel",
            "rost": self.saga_rost or "familjen",
            "historik": self.saga_historik or "av",
            "egna_ord": egna_ord,
        }
        if self.saga_historik != "av":
            payload["handelser"] = [
                {
                    "ar": h.ar,
                    "period": h.period or "",
                    "rubrik": h.rubrik,
                    "text": h.text or "",
                    "narhet": h.narhet,
                    "paverkan": h.paverkan,
                }
                for h in self.handelse_ids.filtered(lambda h: h.verifierad and h.aktiv)
            ]
        else:
            payload["handelser"] = []
        if self.saga_status == "andring_onskad" and self.saga_onskemal:
            payload["tidigare_saga"] = self.saga_publicerad or self.saga_utkast or ""
            payload["onskemal"] = self.saga_onskemal

        try:
            resp = _requests.post(
                f"{url}/saga",
                json=payload,
                headers={"X-Bridge-Secret": secret},
                timeout=120,
            )
            resp.raise_for_status()
            saga = resp.json().get("saga")
        except Exception as exc:
            _logger.error("saga bridge call failed for %s: %s", self.id, exc)
            return self._notify("Bridge-fel", f"Kunde inte nå AI-tjänsten: {exc}", "danger")

        if not saga:
            return self._notify("Ingen saga", "AI returnerade ingen text. Försök igen.", "warning")

        self.write({"saga_utkast": saga, "saga_status": "utkast"})
        self.message_post(
            body="Sagautkast genererat. Läs, redigera och skicka sedan för godkännande.",
            message_type="comment",
            subtype_xmlid="mail.mt_note",
        )
        return self._notify("Klart", "Sagautkast genererat — läs igenom och redigera.", "success")

    def action_batch_generera_saga(self):
        """Batch-körning: sätt längd=medel + historik=plats_i_varlden,
        föreslå händelser, generera saga. Hoppar över poster utan svar
        eller utan publiceringssamtycke."""
        success = 0
        skipped = 0
        for rec in self:
            rec.write({"saga_langd": "medel", "saga_historik": "plats_i_varlden"})
            try:
                rec.action_foresla_handelser()
            except Exception as e:
                _logger.warning("batch: foresla_handelser misslyckades för %s: %s", rec.id, e)

            svar_map = {s.fraga_nr: (s.svar_text or "").strip() for s in rec.svar_ids}
            if not any(svar_map.values()):
                skipped += 1
                continue
            samtycke = rec.samtycke_ids[:1]
            if not samtycke or not samtycke.godkand_publicering:
                skipped += 1
                continue
            try:
                rec.action_generera_saga()
                success += 1
            except Exception as e:
                _logger.error("batch: generera_saga misslyckades för %s: %s", rec.id, e)
                skipped += 1

        return self._notify(
            "Batch klar",
            f"{success} sagor genererade, {skipped} hoppades över (inga svar / ej samtycke).",
            "success" if success else "warning",
        )

    def action_skicka_saga(self):
        self.ensure_one()
        if not (self.saga_utkast or "").strip():
            return self._notify("Tomt utkast", "Skriv eller generera en saga först.", "warning")
        if not self.email:
            return self._notify("Ingen e-post", "Fastigheten saknar e-postadress.", "warning")
        samtycke = self.samtycke_ids[:1]
        if not samtycke or not samtycke.godkand_publicering:
            return self._notify("Saknar samtycke", "Familjen har inte godkänt publicering.", "warning")

        self.write({
            "saga_publicerad": self.saga_utkast,
            "saga_version": self.saga_version + 1,
            "saga_status": "skickad",
            "saga_onskemal": False,
            "saga_godkand_datum": False,
            "status": "vantar_godkannande",
        })
        template = self.env.ref("gsf_jubileum.mail_template_jubileum_saga")
        template.send_mail(self.id, force_send=True)
        self.message_post(
            body=f"Saga (version {self.saga_version}) skickad för godkännande till {self.email}.",
            message_type="comment",
            subtype_xmlid="mail.mt_note",
        )
        return self._notify("Skickat", f"Saga skickad till {self.email}.", "success")

    @api.depends("property_id", "property_id.code", "property_id.name")
    def _compute_namn(self):
        for rec in self:
            p = rec.property_id
            if p:
                rec.namn = p.code or p.name or ""
            elif not rec.namn:
                rec.namn = ""

    def _compute_chatt_url(self):
        base = self.env["ir.config_parameter"].sudo().get_param("web.base.url", "")
        for rec in self:
            rec.chatt_url = f"{base}/jubileum/{rec.unik_token}" if rec.unik_token else ""
            rec.lasvy_url = f"{base}/jubileum/{rec.unik_token}/lasvy" if rec.unik_token else ""

    @api.depends("partner_id", "partner_id.email")
    def _compute_email(self):
        for rec in self:
            if rec.partner_id and rec.partner_id.email:
                rec.email = rec.partner_id.email

    def action_generera_token(self):
        self.ensure_one()
        self.unik_token = str(uuid.uuid4())

    def action_kopiera_chattlank(self):
        self.ensure_one()
        url = self.chatt_url
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": "Chatt-länk",
                "message": url,
                "type": "info",
                "sticky": True,
            },
        }

    def action_skicka_inbjudan(self):
        template = self.env.ref("gsf_jubileum.mail_template_jubileum_inbjudan")
        for rec in self:
            if not rec.email:
                rec.message_post(
                    body="⚠️ Ingen e-postadress registrerad — inbjudan ej skickad.",
                    message_type="comment",
                    subtype_xmlid="mail.mt_note",
                )
                continue
            template.send_mail(rec.id, force_send=True)
            if rec.status == "ej_kontaktad":
                rec.write({
                    "status": "inbjuden",
                    "datum_inbjudan": fields.Date.today(),
                })
            rec.message_post(
                body=f"📧 Inbjudan skickad till {rec.email}.",
                message_type="comment",
                subtype_xmlid="mail.mt_note",
            )

    @api.model
    def skicka_lank_for_email(self, email):
        email = (email or "").strip().lower()
        if not email or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            return
        # Escapa LIKE-wildcards — annars kan t.ex. "%" matcha alla poster
        pattern = email.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        records = self.search([
            ("email", "=ilike", pattern),
            ("status", "not in", ["vill_ej_publiceras"]),
        ])
        if not records:
            return
        template = self.env.ref("gsf_jubileum.mail_template_jubileum_inbjudan")
        for rec in records:
            template.send_mail(rec.id, force_send=True)

    def action_markera_inbjuden(self):
        for rec in self:
            if rec.status == "ej_kontaktad":
                rec.write({"status": "inbjuden", "datum_inbjudan": fields.Date.today()})

    @api.model
    def chat_history_parsed(self, fastighet_id):
        rec = self.browse(fastighet_id)
        return json.loads(rec.coaching_history or "[]")

    def action_reextract_svar(self):
        import requests as _requests
        from ..fragor import FRAGOR

        self.ensure_one()
        history = json.loads(self.coaching_history or "[]")
        if not history:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": "Ingen historik",
                    "message": "Chatthistoriken är tom, inget att bearbeta.",
                    "type": "warning",
                },
            }

        icp = self.env["ir.config_parameter"].sudo()
        url = icp.get_param("gsf.bridge.url", "http://172.19.0.1:8090")
        secret = icp.get_param("gsf.bridge.secret")
        if not secret:
            raise ValueError("gsf.bridge.secret saknas i Odoo-konfigurationen")

        try:
            resp = _requests.post(
                f"{url}/extract",
                json={
                    "fastighet_token": self.unik_token,
                    "history": history,
                    "fragor": FRAGOR,
                },
                headers={"X-Bridge-Secret": secret},
                timeout=60,
            )
            resp.raise_for_status()
            svar_map = resp.json().get("svar")
        except Exception as exc:
            _logger.error("reextract bridge call failed for %s: %s", self.id, exc)
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": "Bridge-fel",
                    "message": f"Kunde inte nå AI-tjänsten: {exc}",
                    "type": "danger",
                },
            }

        if not svar_map:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": "Extraktion misslyckades",
                    "message": "AI returnerade inga svar. Försök igen.",
                    "type": "warning",
                },
            }

        self.svar_ids.unlink()
        SvarModel = self.env["gsf.jubileum.svar"].sudo()
        for nr, rubrik, fraga_text in FRAGOR:
            SvarModel.create({
                "fastighet_id": self.id,
                "fraga_nr": str(nr),
                "fraga_text": fraga_text,
                "svar_text": svar_map.get(str(nr), "") or "",
                "kalla": "clio_chatt",
            })
        n = len(FRAGOR)
        self.message_post(
            body=f"Svar ombearbetade: {n} svarsposter återskapade från chatthistorik.",
            message_type="comment",
            subtype_xmlid="mail.mt_note",
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": "Klart",
                "message": f"{n} svarsposter återskapade.",
                "type": "success",
            },
        }

    def action_skicka_bekraftelse(self):
        self.ensure_one()
        if not self.email:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {"title": "Ingen e-post", "message": "Fastigheten saknar e-postadress.", "type": "warning"},
            }
        template = self.env.ref("gsf_jubileum.mail_template_jubileum_bekraftelse")
        template.send_mail(self.id, force_send=True)
        self.message_post(
            body=f"Intervjusammanfattning skickad manuellt till {self.email}.",
            message_type="comment",
            subtype_xmlid="mail.mt_note",
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {"title": "Skickat", "message": f"Mail skickat till {self.email}.", "type": "success"},
        }
