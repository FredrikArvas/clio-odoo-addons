# CLAUDE.md — clio_keds

Teknisk referens för KEDS Odoo-modulen.
Verksamhets- och projektkontext: `C:\Users\fredr\Dropbox\projekt\KEDS\CLIO.md`

---

## Repo och deploy

| Egenskap | Värde |
|----------|-------|
| Lokal repo | `C:\Users\fredr\git\clio-odoo-addons-passage\` |
| Remote | github.com/FredrikArvas/clio-odoo-addons (branch: 19.0) |
| Senaste push | commit 9e649e2 |
| Server | clioadmin@100.107.127.104 |
| Container | odoo19-odoo-1 |
| Port | 8079 |
| Testdatabas | aiab19b |

---

## Modell

**Modell:** `clio.keds.result`
**Arv:** `mail.thread`, `mail.activity.mixin` (chatter + aktiviteter)
**Version:** 19.0.1.0.0

### Fält

| Fält | Typ | Beskrivning |
|------|-----|-------------|
| q1–q9 | Integer (0–6) | KEDS-frågorna |
| score | Computed | Summa q1–q9 |
| risk_level | Selection | low / high (gräns: score ≥ 19) |
| user_id | Many2one (res.users) | Testtagaren |
| date | Date | Testdatum |
| notes | Text | Fritext |

**Constraint:** `UNIQUE(user_id, date)` — ett test per person och dag

---

## Vyer

- Formulär
- Lista
- Sökning
- Linjediagram (trend)
- Pivottabell

---

## Säkerhet

| Grupp | Rättigheter |
|-------|-------------|
| `group_clio_keds_user` | Ser och skapar egna poster |
| `group_clio_keds_admin` | Ser alla poster |

Record rules: user ser enbart `user_id = uid`.

---

## Tester

Testdatabas: `aiab19b` — 14 tester, 0 fel (per 2026-09-12)

```bash
# Kör tester
docker exec odoo19-odoo-1 odoo -d aiab19b --test-enable --stop-after-init -i clio_keds
```

---

## HTML-version

Fristående repo: https://github.com/FredrikArvas/keds (alla branches)
