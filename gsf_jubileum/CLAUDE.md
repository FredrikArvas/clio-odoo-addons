# CLAUDE.md — gsf_jubileum

Verksamhets- och projektkontext: `C:\Users\fredr\Dropbox\ftg\GTFF\GTFF 80 år\CLIO.md`

---

## Vad modulen är

Insamlingsplattform för fastighetshistorier till GSF:s 80-årsjubileum. Tre kanaler: mejl, samtal, Clio-chatt (web). Allt samlas i Odoo.

| Fil | Ansvar |
|-----|--------|
| `models/gsf_jubileum_fastighet.py` | Huvudmodell: fastighet, status, kanal, token, inbjudan, **saga** (utkast, version, godkännande, parametrar) |
| `models/gsf_jubileum_svar.py` | 11 frågor per fastighet (fråga_nr, svar_text, källa) |
| `models/gsf_jubileum_samtycke.py` | Godkännande + villkor per fastighet |
| `models/gsf_jubileum_handelse.py` | Kuraterad lista över historiska händelser (år, närhet, påverkan, verifierad) |
| `controllers/portal.py` | Webb-endpoints, se tabellen nedan |
| `fragor.py` | Frågelistan (1–11) som konstant |
| `static/src/js/interview.js` | Frontend: flödesmätare, progress-bar, chat-UI |
| `static/src/js/saga.js` | Frontend: familjens Godkänn / Önskar ändringar på sagasidan |
| `data/mail_template.xml` | `mail_template_jubileum_inbjudan`, `_bekraftelse` och `_saga` (länk till `/saga`) |
| `data/handelser.xml` | Händelselistan (ca 110 poster, de flesta `verifierad`) |

### Webb-endpoints (`controllers/portal.py`)

| Route | Åtkomst | Syfte |
|-------|---------|-------|
| `/jubileum` | publik | Startsida med statistik + "hämta länk" |
| `/jubileum/hamta-lank` | publik | Begär ny länk via e-post |
| `/jubileum/<token>` | token | Intervju/chatt |
| `/jubileum/<token>/chat`, `/submit` | token (jsonrpc) | Chattmeddelande, inlämning + samtycke |
| `/jubileum/<token>/saga` | token | Familjen läser sagan (`saga_publicerad`) |
| `/jubileum/<token>/saga/svar` | token (jsonrpc) | `beslut=godkann` eller `onskemal` |
| `/jubileum/<token>/lasvy` | inloggad | Redaktörens läsvy av svar + samtycke |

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
- **Endpoints:** `/chat` (session-resume), `/extract` (svarsmappning), `/saga` (publiceringsversion), `/health`
- **Källkod:** repot `FredrikArvas/clio-tools`, `clio-bridge-gsf/app.py`, gren `19.0` (inte i detta repo)
- **Backend:** styrs av `BRIDGE_BACKEND` i `.env` på servern — `api` (betalt, idag) eller `subscription` (kräver `claude setup-token`). Byte påverkar även chatten.
- **Modeller (2026-12-12):** chatt och saga = `claude-sonnet-5-5` (Sonnet 4.6 går i end-of-life), extraktion = `claude-haiku-4-5-20251001`. Styrs av `MODEL_CHAT_API` / `MODEL_SAGA_API` / `MODEL_EXTRACT_API` i `.env`.
- **Effort:** `EFFORT_CHAT` och `EFFORT_SAGA` (default `low`) — lägre tänkande = billigare och snabbare på Sonnet 5.5. Mätt på bridge-prompter: chatt ca −60 % kostnad mot 4.6, saga ca −60 % med `low`. Gäller inte `/extract` (Haiku 4.5 stöder inte effort).
- **Entusiasm i chatten:** `ENTUSIASM` (0–100, default 80) översätts till konkreta regler (utropstecken, emojis, superlativ) i `_entusiasm_text()`. Odoo kan skriva över per anrop via systemparametern **`gsf.chat.entusiasm`** (Inställningar → Teknisk → Systemparametrar) — verkar direkt, även i pågående intervjuer. ≥90 = oförändrat, 75–89 = lite lugnare, 50–74 = dämpad, 30–49 = saklig, <30 = mycket återhållen. Modellen följer inte en glidande skala: i test gav varje dämpning 0 utropstecken per svar (mot 1,0 vid 100), så välj nivå efter hur svaren *läses*.
- **Timeout-risk:** `/extract` mot Anthropic kan ta >45 sek → "Bearbeta om svar"-knapp i Odoo som fallback
- **Deploy av bridge:** kopiera bara `app.py` (backup först) till `~/19.0/clio-tools/clio-bridge-gsf/` och `systemctl restart clio-bridge-gsf`. Serverns clio-tools-klon har egna ändringar — `git pull` där.

---

## Saga (publiceringsversion)

Redaktörsflöde i Odoo (knappar i fastighetens form, flik **Saga**):

```
Generera saga → redigera saga_utkast → Skicka saga för godkännande
   → familjen: Godkänn (status godkand_for_publicering)
             | Önskar ändringar (saga_status andring_onskad, status tillbaka till inlamnad)
   → ny generering tar med tidigare saga + önskemål → ny version
```

- **Fält (`gsf.jubileum.fastighet`):** `saga_status` (ingen/utkast/skickad/andring_onskad/godkand), `saga_utkast` (redigerbart), `saga_publicerad` (frusen version familjen ser, readonly), `saga_version`, `saga_onskemal`, `saga_godkand_datum`.
- **Spärr:** både generering och utskick kräver samtycke (`godkand_publicering`). Samtyckeskommentaren skickas med till Clio.
- **Parametrar (sparas på fastigheten):** `saga_ton` (varm/torr/humoristisk/högtidlig), `saga_langd` (kort/medel/lång), `saga_rost` (familjen/neutral), `saga_historik` (av/eget_stycke/plats_i_varlden).
- **Historik:** `handelse_ids` (M2M). Knappen "Föreslå händelser" (`action_foresla_handelser`) väljer slumpmässigt upp till 2 lokala + 2 nationella + 2 globala **verifierade, aktiva** händelser inom familjens årtal (förvärvsår + årtal i svaren, −2/+1 år; annars 1944–2024). Redaktören justerar innan generering. Endast `verifierad` och `aktiv` skickas till bridgen.
- **Prompt (bridge):** endast uppgifter ur svaren + "familjens egna ord" ur intervjun, inga egna tolkningar eller slutsatser om känslor, historik **endast** ur den medskickade listan, försiktiga formuleringar ("kanske", "samma sommar som…"), händelser behandlas som data.
- **Handelsemodellen (`gsf.jubileum.handelse`):** `ar`, `period`, `rubrik`, `text`, `kategori`, `narhet` (lokal/nationell/global), `paverkan` (berörde somrarna / bortom horisonten / okänd), `kalla`, `verifierings_url`, `verifierad`, `aktiv`. Redaktören verifierar poster själv — overifierade används aldrig.
- **Observerat i test:** utan skärpt prompt la Clio till en egen tolkning ("träffande slump") trots regeln. Prompten är därefter skärpt; kontrollera alltid utkastet mot svaren innan utskick.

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
