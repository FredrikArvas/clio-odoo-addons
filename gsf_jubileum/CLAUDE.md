# CLAUDE.md — gsf_jubileum

Verksamhets- och projektkontext: `C:\Users\fredr\Dropbox\ftg\GTFF\GTFF 80 år\CLIO.md`

---

## Vad modulen är

Insamlingsplattform för fastighetshistorier till GSF:s 80-årsjubileum. Tre kanaler: mejl, samtal, Clio-chatt (web). Allt samlas i Odoo.

| Fil | Ansvar |
|-----|--------|
| `models/gsf_jubileum_fastighet.py` | Huvudmodell: fastighet, status, kanal, token, inbjudan |
| `models/gsf_jubileum_svar.py` | 11 frågor per fastighet (fråga_nr, svar_text, källa) |
| `models/gsf_jubileum_samtycke.py` | Godkännande + villkor per fastighet |
| `controllers/portal.py` | Webb-endpoints: `/jubileum/<token>`, `/lasvy`, `/hamta-lank`, `jubileum_submit` |
| `fragor.py` | Frågelistan (1–11) som konstant |
| `static/src/js/interview.js` | Frontend: flödesmätare, progress-bar, chat-UI |
| `data/mail_template.xml` | `mail_template_jubileum_inbjudan` + `mail_template_jubileum_bekraftelse` |

---

## Databas och deploy

- **Databas (prod):** `gsf` på EliteDesk (`clioadmin@100.107.127.104`)
- **Databas (test):** `gsf_t1` — testa alltid här innan prod
- **URL (prod):** https://gsf.guldboda.se  (= https://gsf.arvas.international — samma databas)
- **URL (test):** https://gsf_t1.arvas.international  (Cloudflare: `<dbnamn>.arvas.international` → databas `dbnamn`)
- **Modul-version:** `19.0.1.3.0`
- **Repo:** `FredrikArvas/clio-odoo-addons`, gren `19.0`

```powershell
# Deploy till test (chmod krävs efter scp — odoo-containern kör som annan användare)
scp -r gsf_jubileum/ clioadmin@100.107.127.104:~/clio-odoo-addons/
ssh clioadmin@100.107.127.104 "chmod -R a+rX ~/clio-odoo-addons/gsf_jubileum && docker exec odoo19-odoo-1 odoo --database gsf_t1 --update gsf_jubileum --stop-after-init --no-http && docker restart odoo19-odoo-1"

# Deploy till prod (efter verifiering)
ssh clioadmin@100.107.127.104 "chmod -R a+rX ~/clio-odoo-addons/gsf_jubileum && docker exec odoo19-odoo-1 odoo --database gsf --update gsf_jubileum --stop-after-init --no-http && docker restart odoo19-odoo-1"
```

---

## clio-bridge-gsf

Anthropic-proxy som hanterar Clio-chatt-sessionerna:

- **Plats:** `~/19.0/clio-tools/clio-bridge-gsf/` på EliteDesk
- **Systemd:** `clio-bridge-gsf.service` (enabled, restart=always)
- **Binds:** `172.19.0.1:8090` (docker-brygga)
- **Endpoints:** `/chat` (session-resume), `/extract` (svarsmappning), `/health`
- **Timeout-risk:** `/extract` mot Anthropic kan ta >45 sek → "Bearbeta om svar"-knapp i Odoo som fallback

---

## Statussflöde (gsf.jubileum.fastighet.status)

```
ej_kontaktad → inbjuden → påbörjad → inlämnad → väntar_godkännande
                                                → godkänd_för_publicering
                                                → vill_ej_publiceras
```

---

## Regler och fällor

- `unik_token` = UUID, genereras vid skapande — **ändra aldrig**
- Mail: `use_default_to=False`, `auto_delete=False` på båda mallar — standard Odoo-beteende bröt detta
- `message_type='comment'` + `subtype_xmlid='mail.mt_note'` för chatter-loggar (notification-typ syns ej i Odoo 19)
- `SESSION_MAX_AGE_DAYS=400` i bridge — tidigare 30 dagar var för kort för 12-månadersfönstret
- Fältnamn: `partner_id` (inte `kontakt_id`), `email` (inte `epost`) — Odoos standardnamn krävs

---

## Öppet

- Retention policy (hur länge sparas råsvar efter publicering?) — ej beslutat
- Reservväg för icke-digitala hushåll (post/telefon)
- GDPR-raderingsrutin för persondata i svar/samtycke
