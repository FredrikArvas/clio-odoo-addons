# CLAUDE.md — clio_reco (Odoo-modul)

Rekommendationer och betyg i sammanhang — utökar clio_media.
Verksamhets- och projektkontext: `C:\Users\fredr\Dropbox\projekt\Clio-projekt\Clio-Reco\CLIO.md`

---

## Repo och deploy

| Egenskap | Värde |
|----------|-------|
| Lokal repo | `C:\Users\fredr\git\clio-odoo-addons-passage\` |
| Remote | github.com/FredrikArvas/clio-odoo-addons (branch: 19.0) |
| Server | clioadmin@100.107.127.104 |
| Container | odoo19-odoo-1 |
| Testdatabas | examensbyran_t3 |

---

## Modul

**Modulnamn:** `clio_reco`
**Visningsnamn:** Clio Reco — Rekommendationer
**Version:** 19.0.2.0.0
**Beroenden:** `base`, `clio_media`

---

## Modeller

| Modell | Fil | Innehåll |
|--------|-----|---------|
| `clio.media.work` (utökad) | `clio_media_work_reco.py` | Betygsfält på verk via `_inherit` |
| `clio.reco.context` | `reco_context.py` | Sammanhang: fråga, skala, `is_sensitive` |
| `clio.reco.rating` | `reco_rating.py` | Betyg: user + verk + sammanhang, UNIQUE |
| `clio.reco.rating.stat` | `reco_rating_stat.py` | Betygstatistik per verk + sammanhang |

---

## Nyckeldesignbeslut

- **Betyg sitter på verket** per `(user_id, work_id, context_id)` — UNIQUE constraint
- **Samtycke per sammanhang:** `is_sensitive` på `reco_context` — känsliga kräver opt-in
- **Alla betygsättare är `res.users`** — maskinkonton med API-nyckel har kuratorrättigheter
- **Integritet:** betyg och namn syns aldrig för andra utan opt-in
- `clio_reco_web` (portalbetyg, `/recommended`) planeras i R2

---

## Sprintstatus

| Sprint | Status |
|--------|--------|
| R0 | ✅ 2026-10-24 — modulskelett, 241 verk importerade |
| R1a | ✅ 2026-10-25 — clio_media 19.0.1.10.0 |
| R1b | ⏳ Pågår — clio_reco-modell |

---

## Tester

```bash
docker exec odoo19-odoo-1 odoo -d examensbyran_t3 --test-enable --stop-after-init -i clio_reco
```
