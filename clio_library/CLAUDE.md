# CLAUDE.md — clio_library (Odoo-modul)

Odoo 19-modulen för Clio Bibliotek.
Verksamhets- och projektkontext: `C:\Users\fredr\Dropbox\projekt\Clio-projekt\Clio-Library\CLIO.md`

---

## Repo och deploy

| Egenskap | Värde |
|----------|-------|
| Lokal repo | `C:\Users\fredr\git\clio-odoo-addons-passage\` |
| Remote | github.com/FredrikArvas/clio-odoo-addons (branch: 19.0) |
| Server | clioadmin@100.107.127.104 |
| Container | odoo19-odoo-1 |
| Port | 8079 |
| Testdatabas | aiab19b |

---

## Modul

**Modulnamn:** `clio_library`
**Visningsnamn:** Clio Bibliotek
**Version:** 19.0.1.0.0
**Beroenden:** `base`

---

## Importskript (clio-tools)

Python-skript för dataimport ligger i:
`C:\Users\fredr\git\clio-tools\clio-library\`

Flöde: GoodReads / bokfoto → prepare_import.py → import_books.py → Odoo

---

## Tester

```bash
docker exec odoo19-odoo-1 odoo -d aiab19b --test-enable --stop-after-init -i clio_library
```
