# clio-odoo-addons — CLAUDE.md

## Repo

Odoo 19-addons för Clio-plattformen (Arvas International AB).
Server: clioadmin@100.107.127.104 → `~/clio-odoo-addons/`
Instans: https://app.arvas.international (db=aiab, container=odoo19-odoo-1)

Generell Odoo 19-kodstandard: se `ODOO19_STD.md` i detta repo.

---

## Deploy-flöde

Redigera lokalt → push/merge till `19.0` → `git pull` på servern → backup → uppdatera modul → starta om container.
Servern hämtar koden med `git pull`, inte scp, så att den kör exakt samma kod som GitHub
(Fredriks beslut 2026-12-24). Kopiera bara isolerat (t.ex. till `/tmp` i containern) när koden
medvetet inte ska nå den delade katalogen än, t.ex. vid test i engångsdatabas.

```powershell
# 1. På servern: hämta koden (servern har pull.rebase=true och ocommittade clio_cockpit-ändringar)
ssh clioadmin@100.107.127.104 "cd ~/clio-odoo-addons && git pull --no-rebase --ff-only origin 19.0"

# 2. På servern: backup + moduluppdatering
# OBS: backup MÅSTE ligga i /tmp/ — aldrig i ~/clio-odoo-addons/ (Odoo scannar den mappen och kraschar på .bak-mappar)
ssh clioadmin@100.107.127.104
cp -r ~/clio-odoo-addons/clio-modulnamn /tmp/clio-modulnamn.bak-$(date +%Y%m%d%H%M)
docker exec odoo19-odoo-1 odoo --database aiab --update clio_modulnamn --stop-after-init --no-http

# 3. Starta om container
docker restart odoo19-odoo-1
```

SSH-nycklar: `~/.ssh/github_clio` → FredrikArvas, `~/.ssh/examensbyran_deploy` → Examensbyran.

---

## Utgående mail — `installera_mailserver.ps1`

Kopierar mailserverinställningen (inklusive lösenord) för ett eller flera
konton från en databas till andra. Körs från Windows i repots rot.

```powershell
powershell -ExecutionPolicy Bypass -File .\installera_mailserver.ps1 -source-db uap -target-db "db1,db2" -accounts "info@arvas.international" -dry-run
```

| Parameter | Betydelse |
|---|---|
| `-source-db` | Databas där kontot redan fungerar (standard `uap`) |
| `-target-db` | Måldatabaser, kommaseparerade |
| `-accounts` | SMTP-användare, kommaseparerade |
| `-dry-run` | Testar inloggningen men sparar inget |

- **Nytt konto:** lägg in det i Odoo i källdatabasen, testa anslutningen där,
  kör sedan scriptet med `-dry-run` och därefter skarpt.
- **Designval:** hemligheterna finns bara i databaserna. Scriptet innehåller
  inga och kan därför ligga i repot.
- En befintlig post med samma konto och värd skrivs över. Varje konto sparas
  bara om inloggningen lyckas. Inget mail skickas.
- Gäller databaserna i `odoo19-odoo-1`.
- Filen har UTF-8 **med** BOM, annars visar Windows PowerShell 5.1 åäö fel.
  Regeln om BOM nedan gäller Python- och XML-filer på servern.

---

## Vykrav — alla Odoo-moduler

Varje modul som exponerar data ska ha **fyra vyer** i XML:

```xml
<field name="view_mode">list,kanban,pivot,graph</field>
```

- **list** — standardvy, med `decoration-success/warning/danger` för statusfärgning
- **kanban** — kort-vy, minst status-fält och namn
- **pivot** — aggregering, minst ett measure-fält
- **graph** — diagram, minst ett measure + group_by

Undantag tillåts bara för rent transaktionella modeller utan aggregeringsvärde (t.ex. logg-tabeller).

**Vanligt fel — `colspan` på textfält i formulär:**
Långa textfält (`widget="text"`) tar bara halv formulärbredd om `colspan="2"` saknas.
Lägg alltid till `colspan="2"` på `<field widget="text" ...>` inuti `<group>`:

```xml
<field name="target_characteristics"
       widget="text" placeholder="…" nolabel="1" colspan="2"/>
```

---

## Encoding — åäö och BOM

**BOM i Python-filer** är den vanligaste orsaken till att Odoo vägrar ladda en modul.

Regler:
- Skriv alltid filer med Claude Code `Write`-verktyget — aldrig PowerShell `Out-File` eller `Set-Content` (de lägger BOM som standard)
- XML-filer ska alltid börja med `<?xml version="1.0" encoding="utf-8"?>`
- Python-filer behöver **inte** `# -*- coding: utf-8 -*-` i Python 3, men det skadar inte

Diagnos vid mystisk laddningsfel:
```bash
# Kolla BOM på servern
file ~/clio-odoo-addons/clio_modul/__init__.py
# → "UTF-8 Unicode (with BOM) text" = problem
# → "Python script, UTF-8 Unicode text" = ok

# Ta bort BOM
sed -i 's/^\xef\xbb\xbf//' ~/clio-odoo-addons/clio_modul/__init__.py
```

Loggfil vid moduluppdatering: `docker logs odoo19-odoo-1 2>&1 | tail -50`
