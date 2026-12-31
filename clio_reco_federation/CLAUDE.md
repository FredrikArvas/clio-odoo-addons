# clio_reco_federation — CLAUDE.md

Delning av betyg mellan Rådgivare utan central nod. Plan: `PLAN_federation_0..5`
(Dropbox `Clio-projekt/Clio-Reco/`). NCC: #reco.

**Byggt: steg 1 (identiteter), 2 (samtycke och urval), 3 (utskick), 4 (hämtning) och
5 (fjärrtvillingar).**

| Del | Fil |
|---|---|
| Databasens id | `models/federation_identity.py` (`ir.config_parameter`) |
| Personens id och kopplingskod | `models/res_users.py` |
| Verkens nycklar och matchning | `models/federation_matcher.py`, `lib/isbn.py` |
| Mottagare (backoffice: Rekommendationer → Andra Rådgivare) | `models/federation_peer.py` |
| Samtycke | `models/res_users.py` |
| Vilka betyg som får skickas | `models/federation_selection.py` |
| Utskickstabellen och jobbet (en gång per dygn) | `models/federation_publication.py`, `data/publish_cron.xml` |
| Gränssnittet `GET /reco/federation/v1/changes` | `controllers/api.py` |
| Logg och anropsbegränsning (backoffice: Hämtningar) | `models/federation_fetch.py` |
| Hämtning (jobb en gång per dygn) | `models/federation_harvest.py`, `data/fetch_cron.xml` |
| Hämtade personer och betyg | `models/federation_remote.py` |
| Protokollets version och kontroll av svar | `lib/protocol.py` |
| Fjärrtvillingar i motorn och mätning | `models/federation_engine.py` |
| Publik beskrivning `/reco/federation` och notisen vid förslagen | `controllers/about.py`, `views/about_templates.xml` |
| Vägledning för administratörer | `doc/ADMINISTRATOR.md` |
| Rutan i Min profil och texten på personuppgiftssidan | `controllers/portal.py`, `views/portal_templates.xml` |

Metoderna börjar med `_` och är inte nåbara via RPC. **Före en riktig mottagare:** se "Kvar före
utomstående" (ADR-002).

Kedjan är provad 2026-12-31 mellan två tillfälliga databaser över HTTPS med eget certifikat (skript:
Dropbox `Clio-Reco/kedjeprov_federation/`). Inte provad genom Cloudflare-tunneln.

## ADR-001: identiteter (2026-12-31)

**Problem.** Två databaser ska kunna slå ihop betyg utan att utbyta namn, och utan globalt verksregister.

**Beslut.**
- Databas och person får slumpade id:n. Inget härleds ur namn eller e-post.
- Koden för "samma person i två databaser" är en hemlighet; person-id är en hash av den. Den som
  tar emot betyg ser id:t men kan inte räkna ut koden och ta över identiteten.
- Verk får inget nytt id. De skickas med nycklar: TMDB per verkstyp → ISBN (10 och 13 lika) →
  verkstyp + exakt titel + upphovsperson (initial + efternamn).
- En nivå med flera träffar stoppar. Osäkra betyg väntar hellre än att hamna på fel verk.

**Förkastat.** Person-id ur e-post (avslöjar och går att gissa). Person-id som kopplingskod
(mottagaren skulle kunna använda det). Ungefärlig titelmatchning (falska träffar i bokserier).

**Kända luckor.** Översättningar utan gemensam nyckel väntar. "J. Tolkien" och "J.R.R. Tolkien"
räknas som samma, liksom två olika personer med samma initial och efternamn och samma titel.
Samma person-id mot alla parter låter dem lägga ihop profiler: avgörs före en tredje part.
Flaggning av identiska betygsprofiler byggs i steg 4, där fjärrbetygen finns.

**Kopior.** `data/neutralize.sql` ger en neutraliserad kopia nytt databas-id och tömmer personernas
koder. En kopia som inte neutraliseras uppträder som originalet.

## ADR-002: samtycke och urval (2026-12-31)

**Beslut.**
- Delning är av från början och skild från `reco_is_opted_out`, som gäller inom databasen.
- Ja:et gäller de mottagare som visades. En ny mottagare får inget förrän personen sparat igen.
- `CONSENT_TEXT_VERSION` höjs när det som delas ändras; då gäller inget tidigare ja.
- Bara Bokbetyg och Filmbetyg delas. Andra sammanhang går inte att översätta mellan databaser.
- Betyg med `origin` AI eller återkallat `consent` skickas inte. Minst fem delbara betyg krävs.
- Skickas: person-id, verkets nycklar, betyg, skala.
- Ingen mottagare upplagd: ingen ruta i portalen.
- Modulen beror på `clio_reco_web`, eftersom samtycket ges i portalen.

**Förkastat.** Ett allmänt ja för alla framtida mottagare. Stoppa all delning när en ny mottagare
läggs till (raderar data hos befintliga utan att någon bett om det).

**Kvar före utomstående.** Parterna skriver ner vem som ansvarar för vad. Personuppgiftstexten
läses igenom.

## ADR-003: utskick (2026-12-31)

**Problem.** Mottagaren ska kunna hämta bara ändringar, och en radering ska alltid slå igenom.

**Beslut.**
- En tabell över det publicerade, **en rad per mottagare, person och verk**. Planen sa en rad per
  person och verk, men samtycket gäller per mottagare (ADR-002).
- Ett jobb jämför önskat läge med tabellen. Det fångar kaskadraderingar, återkallade ja och
  ändringar direkt i databasen. Jobbet går en gång per dygn; bara ett återtaget ja triggar det direkt.
- Löpnummer per mottagare (`publish_sequence` på posten). Radlåset serialiserar körningarna.
- Raden har ett slumpat eget id. En borttagen rad töms helt och behåller bara id och nummer.
- Nyckeln skickas i `Authorization: Bearer`, aldrig i adressen. Bara SHA-256-hashen sparas.
  Administratören skapar och spärrar; nyckeln visas en gång.
- Endast HTTPS (bakom proxy krävs `proxy_mode = True`). 300 hämtningar per mottagare och timme.
  Nekade anrop skrivs i serverloggen, inte i databasen, så att vem som helst inte kan fylla den.
- Databasen väljs av värdnamnet (`dbfilter`), så adressen till en part är dess egen underdomän.

**Förkastat.** Krokar på varje händelse (missar kaskader och manuella ändringar). Ett gemensamt
nummer för alla mottagare (avslöjar aktivitet hos andra).

**Efter återställning från säkerhetskopia:** tryck "Ny epok" på en mottagare (gäller hela databasen)
*innan* jobbet körs vidare, så laddar mottagarna om allt. Återställningen kan också ha återupplivat
ett ja som personen sedan tagit tillbaka: kontrollera det.

**Kvar.** Raderingen syns för mottagaren först efter nästa jobbkörning och hämtning. Tomma rader
gallras inte. Ingen begränsning per avsändaradress före nyckelkontrollen (ligger på proxyn).

## ADR-004: hämtning (2026-12-31)

**Beslut.**
- Hämtade personer och betyg ligger i egna tabeller. Inga användare, konton eller namn, och de
  publiceras aldrig vidare.
- Sidan och numret sparas tillsammans; jobbet sparar sida för sida. Samma ändring två gånger är ofarlig.
- Ny epok eller nytt databas-id hos källan: allt därifrån raderas och laddas om.
- Raderas också: arkiverad källa, ändrad adress och 30 dagar utan kontakt.
- Allt som tas emot kontrolleras; okända fält släpps, ett felaktigt svar ger att sidan avvisas.
- Högst 10 000 personer och 200 000 betyg per källa, högst 5 MB per svar.
- Bara HTTPS utan omdirigering, så att nyckeln inte följer med någon annanstans. Adress och nyckel
  hanteras bara av administratören.
- Identisk betygsprofil (minst fem betyg) flaggas. Flaggan gör inget själv; steg 5 får använda den.

**Kvar.** Nyckeln till källan ligger i klartext i databasen (den måste kunna skickas). Ett återtaget
ja når mottagaren vid dess nästa hämtning, alltså inom ett dygn.

## ADR-005: fjärrtvillingar (2026-12-31)

**Problem.** Hämtade betyg ska bli förslag utan att någons enskilda betyg syns, och utan att
samma människa räknas två gånger.

**Beslut.**
- Motorn har en utbyggnadspunkt, `clio.reco.engine._external_signals`. Lokala personer är
  användar-id, fjärrpersoner strängar (`remote:<person-id>`).
- Man bidrar för att få, **per källa**: bara betyg från de mottagare som alla i gruppen själva har
  sagt ja till. Ett ja räcker, även med färre än fem egna betyg.
- Räknas inte: person-id som finns här (den egna kopian) och identiska betygsprofiler.
  Samma person-id hos två källor slås ihop.
- Fjärrtvillingar är alltid anonyma. Har ett förslag bara en betygsättare, och den finns utanför,
  visas inget snitt (det skulle vara själva betyget).
- Gömt-verk-testet använder samma underlag, så att effekten går att mäta.

**Förkastat.** Att öppna alla källor så fort personen delat med någon. Att ta bort förslaget helt
när det bara har en betygsättare (tappar de svaga men användbara tipsen).

**Mätning** (administratören, odoo shell): `env['clio.reco.engine']._federation_measure('film')`
ger tvillingar, förslag och träffar i gömt-verk-testet med och utan federation, bara som summor.
Lyckat om träffarna blir fler, inte bara tvillingarna.

**Synlighet (beslutat av Fredrik 2026-12-31).** Förslagssidan säger vilka källor förslagen bygger
på, utan att peka ut vilka förslag. Listan över anslutna Rådgivare visas för inloggade; den publika
sidan beskriver bara hur delningen går till.

**Kvar.** Fjärrpersonens snitt räknas bara på verk som finns lokalt. Alla hämtade betyg läses vid
varje förslag: se över om en källa blir stor.

## ADR-006: avslut av en koppling (2026-12-31)

**Problem.** En arkiverad part nekades, så raderingarna nådde den aldrig; dess kopia försvann
först efter 30 dagar.

**Beslut.**
- Arkivera avslutar delningen: parten är inte längre mottagare, ja:n till den tas bort och det
  hämtade raderas. Nyckeln fortsätter gälla, och det enda parten kan få är raderingar.
- Utskicksjobbet triggas direkt. `deletions_fetched_date` sätts när parten hämtar från sista numret
  och inga levande rader finns kvar.
- Att spärra nyckeln stänger ute parten helt.

**Förkastat.** Ett eget läge "avslutas" med egen knapp (ett steg till att glömma). Att ta bort
nyckeln automatiskt efter bekräftelsen (skrivning i ett anrop utifrån som inte går att ångra).

## Tester

```powershell
python -m pytest clio_reco_federation/tests_lib
```
Odoo-testerna körs i engångsdatabas, se `clio_reco/CLAUDE.md` (`--test-tags /clio_reco_federation`).
