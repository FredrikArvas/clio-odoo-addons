# clio_reco — CLAUDE.md

Betyg, läsningar och smakrådgivare för böcker och film (Odoo 19). Bygger på
`clio_media` (verk, verkstyp, genre, identifierare). Plan: `PLAN_clio_reco_v3.md`
(Dropbox, Examensbyrån/Clio-Reco). Verksamhetsbeskrivning: `CLIO.md` i Dropbox
`Clio-projekt/Clio-Reco/`. NCC: #reco, #media.

Smakrådgivaren är en familjetjänst med egen databas `smakradgivaren`
(installationsprofil `odoo_smakradgivaren` i detta repo). Modulen finns också i
`examensbyran`, där `odoo_examensbyran` beror på den.

## Struktur

| Del | Fil | Innehåll |
|---|---|---|
| R1 | `models/reco_context.py`, `reco_rating.py`, `reco_rating_stat.py` | Sammanhang, betyg (unikt per verk+sammanhang+person), statistikvy |
| R6a | `models/reco_reading.py` | Läsning/tittning: status, datum, format, källa, andel. Unik per (person, verk, läsdatum) → omläsning stöds |
| R6a | `models/reco_group.py`, `res_users.py` | Smakgrupp (familj/bokklubb) styr vem som får jämföras; `reco_is_machine`, `reco_show_as_twin` |
| R6a | `models/reco_person_map.py` | Användare ↔ etikett i källfiler, Netflix-profil, FM-Pers-ID (+ verifierad-flagga) |
| R6a | `models/reco_match_queue.py`, `reco_import.py` | Importtjänst + kö för oklara träffar (inget betyg skrivs förrän raden lösts) |
| R4 | `models/reco_engine.py` + `lib/engine_core.py` | Motor: Odoo-lagret hämtar signaler (sudo), kärnan rankar deterministiskt |
| R4 | `wizard/reco_advisor.py` + `lib/motivation.py` | Backend-wizard, AI-motivering (bara titel/genre/siffror) eller mall |
| — | `wizard/reco_hidden_test.py` + `lib/hidden_test.py` | Gömt-bok-testet (se ADR-003) |
| — | `lib/matching.py`, `lib/parsers.py` | Titel/författare-matchning, Goodreads (CSV + xlsx)/Notion/Bokregister-parsers (ren Python) |
| — | `models/reco_person.py`, `reco_membership.py` | SQL-vyer för menyerna Personer och Medlemmar (bara administratör) |
| — | `views/reco_book_views.xml`, `reco_tag_views.xml` | Menyerna Media → Böcker/Film och Taggar (kurator; räknar det användaren får se) |
| — | `views/menu.xml` | Importera → Storytel, Goodreads, Netflix (reco-administratör) |
| — | `scripts/` | `normalize_sources.py` (lokalt), `setup_people.py` + `run_import.py` (odoo shell) |

## Betygskön (`models/reco_queue.py` + `lib/queue.py`)

Gemensam för portal och backoffice. Metoderna börjar med `_` (inte nåbara via RPC):
`_queue(person, kind, skip_ids)`, `_answer(person, verk, 1–5 | 'wish' | 'not_read')`,
`_search_works(term, kind)`.

- Först egna lästa utan betyg, sedan tre "vanliga" (≥ 2 andra läsare i mina smakgrupper)
  och två "delade" (≥ 3 betyg, störst spridning). Visa aldrig vem eller hur många.
- Genreval per person: "Aldrig" filtreras bort ur förslag och gruppens kö, "Helst inte"
  sorteras sist (`engine_core.rank`, `avoided`). I en grupp räcker att en har valt det.
- Genrerna bildar ett träd i två nivåer (`clio_media/models/genre_tree.py`: film och skönlitteratur
  efter ETSI EN 300 468, fakta efter Thema). Ett val på en grupp gäller genrerna under, utom dem
  personen valt för sig (`res.users._reco_genres`). "Gillar" påverkar inte rankningen än.
  Nya fält ligger i `clio_media`: kör `-u clio_media` i **alla** databaser som har modulen.
- "Inte läst" sparas i `clio.reco.skip`; läsningen behålls (annars återskapar importen den)
  med status `not_seen`. "Vill inte läsa" är samma post med `is_unwanted`: verket föreslås
  inte för personen eller grupper där hen ingår. Import gör den aldrig läst igen; betyg eller en ändring för hand gör det.
- `entered_by_id` ("Ifyllt av") sätts alltid i modellen. Utan `sudo()` blir `origin`
  `manual`; import går via `sudo()` och behåller `import`.
- Ombud kräver reco-administratör och sker med `sudo()` i metoden: administratörer har
  ingen ORM-rätt till andras privata betyg, och det är avsiktligt oförändrat. Ett betyg
  som personen själv fyllt i kan ombudet inte ändra via kön.

## Tester

```powershell
python -m pytest clio_reco/tests_lib          # ren Python, ingen Odoo (lib/)
```
Odoo-tester (`tests/`) körs i en **engångsdatabas** så att delade addons och
prod inte påverkas:
```bash
# kopiera clio_reco till containerns /tmp/reco_ci och lägg den först i addons-path
odoo -c /etc/odoo/odoo.conf --addons-path=/tmp/reco_ci,<ordinarie path> -d reco_ci_x \
     -i clio_reco --test-enable --test-tags /clio_reco --stop-after-init \
     --http-port=18069 --gevent-port=18072      # --no-http räcker inte i 19.0
```
Med webbtester (`clio_reco_web`) måste `--db-filter='^<databas>$'` med: annars svarar
servern 404 och testerna faller utan att något är fel i koden.

## Utvärdering av motorn (`scripts/evaluate.py`)

Systematisk variant av gömt-bok-testet, lokalt och utan Odoo (`lib/evaluation.py`).
Underlag och `loggbok.csv` ligger i Dropbox `Clio-Reco/utvardering/`, aldrig i git.

```powershell
python clio_reco/scripts/evaluate.py frys --csv <goodreads-mapp> --ut <datamapp> --slakt <nycklar>
python clio_reco/scripts/evaluate.py kor --underlag <fil.json> --andra shrinkage=3
python clio_reco/scripts/evaluate.py kor --underlag <fil.json> --andra shrinkage=3 --kontroll
```

Regler: ändra en sak i taget på justeringshalvan och pröva vinnaren en gång på
kontrollhalvan. Halvan följer boken, så nya ögonblicksbilder delar likadant.
`--metod rostning|popular` och `--grupp slakt` ger alternativen.

Grupper (`lib/group_evaluation.py`, logg `grupplogg.csv`):
`evaluate.py grupper --underlag <fil.json> --storlekar 3 4 5 6 --strategi medel|turas|popular`.
Alla släktkombinationer, stabilt urval (`--max-forsok`). "Avvikare" är medlemmen med minst lik smak.
Försöken överlappar kraftigt, så inget signifikanstest räknas för grupper. Genrer saknas i
underlaget (Goodreads-CSV har inga), så genrejusteringen mäts inte.

## Import (persondata stannar utanför repo)

1. Lokalt: `python clio_reco/scripts/normalize_sources.py --people <personfil> --out <fil>`.
   Personfilerna ligger i Dropbox `Clio-Reco/` (namn/e-post/filnamn), en per databas:
   `reco_people.json` (examensbyran) och `reco_people_smakradgivaren.json`.
2. Kopiera JSON till containern, kör `setup_people.py` och sedan `run_import.py` i `odoo shell`
   med `RECO_DRY_RUN=1` först (torrkörning = riktig körning som rullas tillbaka → exakta siffror).
   `odoo shell` behöver egna portar: `--http-port=18070 --gevent-port=18073 --no-http`.
3. Ta backup av databasen före `RECO_DRY_RUN=0`. Ta bort JSON-filerna från servern efteråt.

Källor per person i personfilen:
- `goodreads_csv_key` + globalt `goodreads_csv_dir`: CSV från `clio-tools/clio-library/goodreads_fetch.py`
  (`goodreads_<nyckel>_all.csv` / `_read.csv`, semikolon). Kolumnen `status` styr (read, to-read,
  currently-reading → Pågår, did-not-finish → Avbruten) och `hyllor` blir taggar på läsningen
  (`clio.reco.tag`; importen lägger bara till taggar). Äldre filer utan `status`: read-filen avgör,
  annars betyg eller läsdatum. Hämta med `--shelf all`. Har företräde före xlsx.
- `goodreads_xlsx`: äldre kopia av Goodreads "My Books" (ankras på snittbetygscellen).
- Globalt `notion_json` och `bokregister_csv` (+ `bokregister_rating_columns`).

Importen är idempotent: läsningar matchas på (person, verk, läsdatum); en källa med datum fyller i
en odaterad läsning, en källa utan datum uppdaterar den senaste, och en läst bok blir aldrig
"vill läsa" igen. "Pågår"/"Avbruten" ersätter bara en odaterad "läst" från samma källa. Manuella betyg skrivs aldrig över. Olika delnummer i titeln är olika verk.

Inloggningar och hemligheter som sätts via skript: läs värdena ur serverns egen `.env` — värden
som skrivs ut av Python på Windows och pipas över ssh får ett osynligt `\r`. Verifiera i databasen.

Netflix (R6b): menyn **Importera Netflix** (`lib/netflix.py`, `models/reco_netflix.py`) tar
profilens egen visningshistorik (`Title`, `Date`; hämtas per profil på Netflix) och, som tillval,
`Ratings.csv` ur kontoexporten (då anges profilens namn). Läs aldrig andra filer ur kontoexporten.
**Bara filmerna** (`_import_catalog`) lägger in verken utan person: inga tittningar, betyg eller
profil. Motorn föreslår ett sådant verk först när någon jämförbar person har kopplats till det.
Historiken saknar tittartid, upphov och typ:
- Serie känns igen på säsongs- eller avsnittsled, eller på ett namn som flera titlar börjar med
  (säsong 1 skrivs ofta `Serie: Avsnitt`). Resten är filmer.
- Alla filmer räknas som sedda. Serie: ≥ 3 avsnitt = sedd, 1–2 = avbruten (pågår inom 60 dagar).
- Titlar kopplas bara vid exakt träff inom samma verkstyp (ingen kö).
- Tummar 1/2/3 → betyg 2/4/5 i Filmbetyg.

**TMDB** (`lib/tmdb.py`, `models/reco_tmdb.py`): cron hämtar engelsk titel och affisch till
filmer och serier, samt beskrivning (svensk, annars engelsk) när verket saknar en, och regissör (film) eller skapare (serie) i `author`, genrer och antal röster (`tmdb_votes`). Nyckeln ur `TMDB_API_KEY` i `/opt/odoo19/.env` (parametern
`clio_reco.tmdb_api_key_env` byter namnet). Bara titel och typ skickas. Osäkra träffar lämnas
tomma; ange `TMDB-id` på verket för att rätta. TMDB kräver källangivelse i portalen och ny
hämtning inom sex månader (här 150 dagar).

**Bokomslag** (`lib/openlibrary.py`, `models/reco_cover.py`): hämtas från Open Library på ISBN och
sparas på verket. Bara numret skickas. **Avstängt som förval:** systemparametern
`clio_reco.openlibrary_daily` (högsta antal böcker per dygn, t.ex. 200) slår på det per databas.
- Dagtid (08–20 svensk tid), långsamt och oregelbundet med avsikt: jobbet väcks var 20:e minut, hoppar
  över ungefär varannan gång och tar annars 4–15 böcker med 4–12 sekunders paus. Ungefär 170 per dygn.
- En bild som finns skrivs aldrig över. Fel omslag: ta bort eller byt bilden, det hämtas inte igen.
- "Saknas" prövas igen efter 180 dagar eller när boken får ett nytt ISBN.
- `/api/books` ger utgåvans eget omslag. `search.json` ger verkets, ofta från en annan utgåva.

### ADR-004 (2026-12-30): Open Library som omslagskälla
**Problem:** 3036 böcker saknar bild. **Valt:** Open Library, sparat lokalt: direktlänkade bilder
skulle visa dem vilka böcker läsarna tittar på. **Stickprov (50 ISBN):** Libris 37 (28 av 31 svenska),
Google Books 18, Open Library 14 (2 av 31 svenska). **Förkastat:** Libris (villkoren förbjuder
nedladdning) och Google Books (permanenta kopior förbjudna, logotyp krävs). Open Library ger ingen
licens till omslagen; förlagens rätt kvarstår. Tillstånd från KB/Bokinfo för svenska omslag är inte sökt.

FileMaker-betyg importeras inte förrän Pers-ID-mappningen är verifierad.

## Storytel-import (`models/reco_storytel.py`, `lib/storytel.py`)

Guiden **Importera Storytel** (reco-administratör). Exporten saknar författare och betyg.
Författare hämtas från Libris på ISBN (`lib/libris.py`, bara numret skickas), sparas i
`clio.reco.isbn` och hämtas av cronjobbet. Kör samma fil igen för att få med nya träffar.

- Bokposition ≥ 90 % = läst, 10–89 % = pågår (bokmärke inom 60 dagar) annars avbruten, < 10 % hoppas över.
- Bok utan författare som inte redan finns på ISBN importeras inte.
- Går att köra om: en Storytel-läsning per verk, ett satt läsdatum flyttas aldrig.
- Kund-ID sparas på personkopplingen; en fil från ett annat konto avvisas.
- `_import_file(user, content, dry_run)` är tänkt att återanvändas av portalen.

### Arbetsgång
1. Förhandsvisa. Okända ISBN ställs i kö; uppslagen tar ungefär en sekund vardera eller mindre.
2. Förhandsvisa igen när raden om ISBN-uppslag är borta, sedan Importera.
3. Lös **Oklara träffar** en i taget. Jämför titel och båda författarna.
4. Kör samma fil en sista gång, så sparas ISBN för de lösta raderna.

### Kända begränsningar (första skarpa importen 2026-12-28)
- Matchningen föreslår för lätt andra delar i en serie ("… och ufo-mysteriet") och samma titel av
  annan författare. Felkopplade rader kräver rättning i `odoo shell`: kön har ingen ångra-knapp.
- En import efter en felkoppling sparar källbokens ISBN på fel verk. Rätta före nästa import.
- Böcker som Libris saknar väntar. Vid första importen fylldes författaren i för hand i
  `clio.reco.isbn` (från Storytels öppna sökning); modellen har ingen vy.
- Flera författare ska skrivas med `&`: ett ensamt kommatecken tolkas som "Efternamn, Förnamn".
- Personuppgiftstexten nämner inte Libris än.

## Goodreads-import (`models/reco_goodreads.py`, `lib/goodreads.py`)

Guiden **Importera Goodreads** (reco-administratör) tar den egna bibliotekscsv:n
(goodreads.com/review/import → Export Library). GDPR-exporten (zip) saknar författare och ISBN
och stöds inte.

- `Exclusive Shelf` blir status, övriga hyllor taggar, betyg 0 = inget betyg. Format lämnas okänt.
- Recensioner och privata anteckningar läses inte.
- Exporten har inget konto-id: kontrollera att rätt person är vald.
- En läsning från en annan källa behåller källa och format; taggar och betyg läggs till.
- `_import_file(user, content, dry_run)` är tänkt att återanvändas av portalen.

## Konfiguration (Systemparametrar, prefix `clio_reco.`)

`min_overlap`, `shrinkage`, `pearson_weight`, `min_twin_likes`, `genre_penalty`,
`genre_boost`, `damping`, `wished_boost`, `implicit_score`, `implicit_weight`,
`llm_enabled`, `llm_model` (modell-id, aldrig i kod), `llm_api_key_env`
(namnet på miljövariabeln som håller API-nyckeln).

## Deltagande (`res.users.reco_is_opted_out`)

Påslaget deltagande är förval. Den som stänger av räknas varken i andras förslag,
betygskö eller statistik, och kan inte väljas av andra. Egna förslag påverkas inte.
Ny kod som läser andras betyg eller läsningar måste gå via `_comparable_users`
eller filtrera på fältet.

## Odoo 19-fallgropar (verifierade)

- `@api.constrains` körs som **sudo** → `self.env.su` är alltid sant i en constraint.
  Kontrollera `self.env.user` i stället (rättat i `reco_rating._check_rating` 2026-12-24).
- `res.users.group_ids` (inte `groups_id`).
- `models.UniqueIndex("(a, b, COALESCE(c, ...))")` för unikhet med NULL.

## ADR-001 (2026-12-24): Smakrådgivaren byggs i clio_reco, inte i separat modul

**Problem:** R6a/R4 behöver nya modeller och fält på `res.users`/`clio.media.work`.
`clio_reco` är installerad i både `examensbyran_t3` och produktionsdatabasen
`examensbyran`, och alla databaser delar addons-katalogen i `odoo19-odoo-1`.

**Valt:** bygga ut `clio_reco` (version 19.0.3.0.0). Fredrik vill inte ha parallella
moduler som princip.

**Förkastat:** separat modul `clio_reco_advisor` (skulle isolera prod, men ge två
moduler för samma domän).

**Påverkan:** vid deploy till den delade katalogen måste **alla** databaser med
`clio_reco` uppgraderas samtidigt (`-u clio_reco` i varje databas där modulen är
installerad), annars saknas tabeller/kolumner i den databas som inte uppgraderats.
Ändringen är additiv (nya tabeller/kolumner, nya sammanhang och parametrar);
befintliga betyg och verk ändras inte. Backup före uppgradering.

**Status 2026-12-24:** deployad och importerad i `examensbyran` (19.0.3.0.0).
`examensbyran_t3` är raderad.

**Status 2026-12-25:** egen databas `smakradgivaren` (https://smakradgivaren.arvas.international)
med profilen `odoo_smakradgivaren`; Goodreads-CSV för tio profiler importerad (100 % matchning). Databaser med `clio_reco`: **`examensbyran` och `smakradgivaren`** — båda
måste få `-u clio_reco` vid deploy. `smakradgivaren` ingår i `ROTATE_DATABASES_19`.
LLM-nyckeln kommer från `ANTHROPIC_API_KEY` i `/opt/odoo19/.env` (env_file i compose);
byte kräver `docker compose up -d` i `/opt/odoo19`.

**Status 2026-12-29 (gäller före ovan):** databaser med `clio_reco`: **`mediaradgivaren`,
`smakradgivaren` och `examensbyran`**; `clio_reco_web` i de två första. Testkopiorna `_t1`
uppgraderas inte automatiskt.

Driftsättning:
1. Säg till den som betygsätter i portalen. Mellan `-u` och omstart kan den ge serverfel.
2. `pg_dump` av alla tre, med `umask 077` bara i en underskal runt kopian.
3. `git merge --ff-only origin/19.0` i serverns `~/clio-odoo-addons`.
4. `-u` i varje databas; kontrollera `latest_version` och att loggen saknar ERROR.
5. `docker compose restart odoo` först därefter.

## ADR-002 (2026-12-24): Rankning lokalt och deterministiskt, LLM bara för text

Likhet = 0,6·Pearson (normaliserade betyg) + 0,4·Jaccard (gillade, ≥ 4), krympt
med n/(n+10), minst 5 gemensamma. Gruppen jämförs som en samlad profil.
Implicit läsning = 4 med vikt 0,4 (× andel/avsnitt). Explicit betyg skriver över.
Till LLM skickas titel, upphov, genre och siffror — aldrig namn. Saknas nyckel,
modell eller svar används mall.

## ADR-003 (2026-12-25): Förtroende byggs med gömt-bok-test

**Problem:** användaren kan inte avgöra om rådgivarens förslag är bra.

**Valt:** dölj ett verk som den inloggade redan gillar, kör den vanliga motorn och
visa vilken plats verket får. Samma lista jämförs med en ren "mest gillad"-lista.
"Testa alla" ger andelen träffar bland de 8 första (tak 200 verk per körning).

**Förkastat:** bok-till-bok-rekommendation ("de som gillade X gillade också …").
Det är en annan motor än den som används, och saknar facit.

**Integritet:** testet gäller alltid `env.user`, och bara verk hen själv gillat —
annars skulle plats och antal tvillingar avslöja vad andra har läst.

## Spärrade titlar (2026-12-30)

`clio.reco.blocked`: verket raderas (med tittningar och betyg) och titeln hoppas över i
Netflix-importen. TMDB-hämtningen gör det själv för nyckelorden i `lib/tmdb.py`
(`BLOCKED_KEYWORDS`, bl.a. "eroticism"); för hand via **Radera och spärra** i Film-listan.
Titlar utan TMDB-träff måste spärras för hand. Spärren tas bort under Spärrade titlar.

## Personer utan konto (2026-12-31)

`clio.reco.engine._external_signals` ger motorn betyg från personer som inte är användare här
(nyckeln är en sträng, inte ett användar-id). Kod som slår upp personer ur motorn måste klara
det. Används av `clio_reco_federation`, se dess ADR-005.
