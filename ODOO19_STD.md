# Odoo 19 — Kodstandard för clio_*-moduler

**Fastställd:** 2026-04-25 | **Uppdaterad:** 2026-11-28

---

## Modulstruktur

```
clio_modul/
├── __manifest__.py
├── __init__.py
├── models/
│   ├── __init__.py
│   └── clio_modul_entitet.py   ← en modell per fil
├── views/
│   └── clio_modul_entitet_views.xml
├── security/
│   ├── ir.model.access.csv
│   └── security.xml
└── data/                        ← valfritt, för initiala data
```

En modell per fil — filnamnet = modellnamnet (t.ex. `clio_tool_heartbeat.py` för `clio.tool.heartbeat`).

Manifest-version: `X.0.A.B.C` där X matchar Odoo-versionen (t.ex. `19.0.1.2.0`). Bumpas vid portning.

---

## Modellattributordning (toppen av klassen)

```python
_name        = "clio.modul.entitet"
_description = "Beskrivning"
_inherit     = "..."           # om ärvd
_order       = "name"
_rec_name    = "name"
```

**Constraints:** använd `models.Constraint`, inte `_sql_constraints`.
Attributnamnet **måste börja med `_`** (t.ex. `_unique_x = models.Constraint(...)`) —
annars kraschar Odoo 19 vid laddning. `_sql_constraints` ger WARNING och konverteras när modulen ändå rörs.

---

## Fältdefinitioner

- Fält definieras före metoder
- `copy=False` på audit-fält (datum, tillstånd som inte ska kopieras vid duplicering)
- `index=True` på sökbara fält (t.ex. `tool_name`, `partner_id`)
- `required=True` på obligatoriska fält
- Selection-värden: lowercase med underscore (`ok`, `warning`, `error`)
- `help=` på fält som inte är självförklarande

---

## Metodordning och namngivning

Ordning i klassen:
1. Klassvaribler (`_name`, `_description`, …)
2. Fältdefinitioner
3. Compute-metoder (`@api.depends`, prefix `_compute_*`)
4. Constraint-metoder (`@api.constrains`, prefix `_check_*`)
5. Onchange-metoder (prefix `_onchange_*`)
6. CRUD-overrides (`create`, `write`, `unlink`)
7. Business actions (`action_*`, kallas från knappar i vyer)
8. Privata hjälpmetoder (prefix `_`)

Använd alltid `self.ensure_one()` i metoder som opererar på en enda post.

---

## Logging

```python
_logger = logging.getLogger(__name__)  # alltid _logger, aldrig log eller logger
```

---

## XML-ID-konvention

```
action_modellnamn_verb      → action_clio_tool_heartbeat_list
view_modellnamn_vytyp       → view_clio_tool_heartbeat_form
menu_modellnamn             → menu_cockpit_heartbeat
access_modellnamn_grupp     → access_clio_tool_heartbeat_user
```

---

## Vyer

- **Listvy (`<list>`):** `decoration-success/warning/danger` sitter på `<list>`-taggen, inte på `<field widget="badge">`
- **Formulärvy:** gruppera med `<group string="...">`, undvik nakna fält
- **Sökvy:** definiera `<search>` med relevanta filter och `groupby`
- `column_invisible` istället för `invisible` på listkolumner

Alla moduler som exponerar data ska ha list + kanban + pivot + graph (se CLAUDE.md).

---

## Säkerhet

- Alltid minst två rader i `ir.model.access.csv`: `_user` (läs) och `_admin` (full)
- Grupper definieras i `security/security.xml` med `module_category_clio` som kategori
- `ir_rules.xml` för post-nivåbehörighet (multi-user/multi-company)

---

## Namnstandard — addon vs CLI

| Typ | Separator | Exempel |
|-----|-----------|---------|
| Odoo-addon (katalog + paket) | `_` underscore | `clio_obit`, `clio_job` |
| Python CLI-agent | `-` hyphen | `clio-agent-obit`, `clio-agent-job` |

Tre distinkta markörer — prefix, separator och plats — gör att de aldrig förväxlas.
Underscore i addonnamn är ett Odoo/Python-krav, inte ett stilval.

---

## Repo- och branchstandard (OCA-konvention)

Fastställd 2026-05-18.

- Versionsnummer som branchnamn: `19.0` (aktiv), `18.0` (under avveckling)
- Sedan konsolideringen 2026-07-19 är `19.0` enda aktiva branchen
- Repos: FredrikArvas/clio-odoo-addons, FredrikArvas/clio-tools, Examensbyran/*

---

## Mount-konvention (Docker)

- En volym-mount per repo i `docker-compose`
- Montera repo-roten (Odoo scannar rekursivt)
- Undantag: clio-tools monterar `odoo-addons/` eftersom repo-roten innehåller Python-agenter
- Nya moduler från externa org: klona till `/home/clioadmin/<org>/`, ny volym + `addons_path`-rad
- Odoo tar första träffen vid namnkollision — ordningen i path spelar roll

---

## Python-backend (odoo_reader.py / odoo_writer.py)

- Anslutning via `clio_odoo.connect()` — aldrig direkt `pyodoo-connect`
- `get_odoo_env()` returnerar `None` (inte exception) om anslutning misslyckas
- Heartbeat skrivs alltid vid körningsslut — även vid tyst körning utan nya objekt
- Odoo är aldrig ett hårdberoende — alla `except`-block loggar och fortsätter

---

## Beslutslogg

| Datum | Beslut | Varför |
|-------|--------|--------|
| 2026-04-25 | Kodstandard fastställd | Enhetlig struktur gör moduler utbytbara och granskningsbara |
| 2026-05-18 | OCA-konvention för brancher | Följer ekosystemets standard, gör OCA-moduler enkla att spåra |
| 2026-08-08 | Standarderna brutna ur versionskorten | Gäller oavsett version, låg tidigare inbäddade i Odoo 18-kortet |

## Licens

All egen kod är AGPL-3 (`LICENSE`). Varje `__manifest__.py` har `'license': 'AGPL-3'`.
Kod som bygger på andras behåller deras upphovsnotis och licens.
