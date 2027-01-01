# clio-odoo-addons — CLAUDE.md

## Repo

Odoo 19-addons för Clio-plattformen (Arvas International AB).
Server: clioadmin@100.107.127.104 → `~/clio-odoo-addons/`
Instans: https://app.arvas.international (db=aiab, container=odoo19-odoo-1)

Generell Odoo 19-kodstandard: se `ODOO19_STD.md` i detta repo.

---

## Var ändringen provas

Testmiljön (`odoo19-test`, `http://odoo.test:8179`, utan internet) beskrivs i
`clio-tools/clio-odoo-test/CLAUDE.md`. Reglerna här går före äldre skrivningar om `_t1`-kopior i
modulernas `CLAUDE.md`.

| Fråga | Engångsdatabas `<namn>_ci` | Testmiljön |
|---|---|---|
| Vad den svarar på | Går modulen att installera från tomt, och går testerna igenom? | Håller ändringen mot riktig data, och ser den rätt ut? |
| Kod | Får vara opushad | Pushad till `19.0` |
| Data | Tom | Kopia ur nattens säkerhetskopia |
| Livslängd | Tas bort samma pass | Ligger kvar |

**Engångsdatabas räcker inte** när ändringen ska till produktion och något av detta gäller:

- modulen är redan installerad någonstans (`-u` mot befintlig data)
- fält tas bort, byter namn eller typ, eller det finns en migrering
- vyer, portal eller webbsidor ändras, så att Fredrik bör klicka igenom

Det vanliga för en ändring av en befintlig modul är båda: engångsdatabas under bygget, sedan testmiljön.
Ändringar utan körbar kod (dokumentation) behöver ingetdera.

### Testdata ja, demodata nej (Fredrik 2027-01-01)

- Varje rättad bugg och ny logik får ett test som **skapar sin egen data**.
- Moduler får **inga demodata**. Testmiljöns kopia av riktig data används för att klicka igenom. Verkar ett
  undantag behövas, fråga Fredrik först.
- Data som modulen kräver för att fungera (typer, kategorier) hör till `data/` och är inte testdata.

### Engångsdatabas

Körs i testcontainern, inte i produktionens Postgres. Kopiera koden till `/tmp/<namn>_ci` i containern
(`scp` till servern, sedan `docker cp`), och kör på servern:

```bash
docker exec odoo19-test-odoo-1 sh -c 'P=$(grep ^addons_path /etc/odoo/odoo.conf | cut -d= -f2 | tr -d " ");
  odoo -c /etc/odoo/odoo.conf -d NAMN_ci --db-filter="^NAMN_ci$" --addons-path=/tmp/NAMN_ci,$P \
  --http-port=8899 --gevent-port=8898 -i MODUL --test-enable --test-tags /MODUL --stop-after-init'

# Städa, alltid. --force behövs eftersom testets Odoo kopplar upp sig mot nya databaser.
docker exec odoo19-test-db-1 dropdb -U odoo --force NAMN_ci
docker exec odoo19-test-odoo-1 rm -rf /var/lib/odoo/.local/share/Odoo/filestore/NAMN_ci /tmp/NAMN_ci
```

### Testmiljön

```bash
cd ~/19.0/clio-tools/clio-odoo-test
P=~/19.0/clio-tools/.venv/bin/python
$P release.py uppdatera --run     # hämtar 19.0 till test och kör -u på ändrade, installerade moduler
# prova i test
$P release.py godkann --run       # bara när Fredrik har provat och sagt ja
$P deploy.py                      # torrkörning, visa den för Fredrik
$P deploy.py --run                # bara på Fredriks uttryckliga ja
```

- **Ny modul:** `uppdatera` och `deploy.py` installerar inte. Installera för hand i test, och i prod efteråt.
- **Databas som saknas i test:** `load_test_data.py --db DB --run`.
- **Externa integrationer** (Bokio, mail, Anthropic) går inte att prova i test.
- `deploy.py --run` är inte körd skarpt än. Första gången görs tillsammans med Fredrik.

## Deploy för hand

Används tills `deploy.py` har körts skarpt, eller vid brådska när Fredrik säger till. Observera att
`git pull` tar med allt i `19.0`, även det som inte har provats.

Servern hämtar koden med `git pull`, inte scp, så att den kör exakt samma kod som GitHub
(Fredriks beslut 2026-12-24).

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
