# Delning mellan Rådgivare: vägledning för administratörer

För dig som ska koppla din Rådgivare till en annan, eller sätta upp en egen.
Beskrivningen för användare finns på `/reco/federation` i en installerad Rådgivare.

## Så fungerar det

Det finns ingen central nod. Varje databas har en lista över **andra Rådgivare**. En post gäller
båda riktningarna: att parten får hämta från oss (hämtningsnyckel) och att vi hämtar från parten
(adress och nyckel). En databas skickar bara sina egna användares betyg, aldrig det den har hämtat.

```
A: användare säger ja -> utskickstabell  <-- B hämtar ändringar (HTTPS + nyckel)
                                             B lagrar utan namn och räknar själv
```

| Skickas | Skickas aldrig |
|---|---|
| Slumpat person-id | Namn, e-post |
| Verkets nycklar (TMDB, ISBN, titel och upphovsperson) | Kommentarer, datum |
| Bok- och filmbetyg med skala | Andra sammanhang, mat, AI-satta betyg |

Uppgifterna är inte anonyma. Utskick och hämtning går var sin gång per dygn. Ett återtaget ja
läggs i utskicket direkt och når mottagaren vid dess nästa hämtning.

## Innan ni kopplar ihop er

1. **Skriv ner vem som ansvarar för vad.** Varje part ansvarar för det den tar emot.
2. **Läs igenom er personuppgiftstext** så att den stämmer med delningen.
3. Kom överens om vem som kontaktas vid radering, fel och misstänkt läckt nyckel.
4. Dela inte betyg som ni saknar samtycke för, till exempel skrapade eller importerade åt andra.

## Vad servern behöver

- Odoo 19, PostgreSQL och en egen adress med giltigt HTTPS-certifikat.
- Bakom en proxy: `proxy_mode = True`, annars nekas hämtningen (403).
- Flera databaser på samma server: varje databas har sin egen underdomän (`dbfilter`).
- Moduler ur [kodförrådet](https://github.com/FredrikArvas/clio-odoo-addons), gren `19.0`:
  `clio_reco_federation`, `clio_reco_web`, `clio_reco`, `clio_media`, `clio_magic_login`.
- Odoos egna `portal`, `website`, `mail` och `auth_signup`.
- Python: `requests`; `openpyxl` för inläsning av filer.
- Utgående e-post för inloggningslänkar. Valfritt: nycklar till TMDB och Anthropic.

**En ny Rådgivare har en tom verkskatalog.** Hämtade betyg matchas bara mot verk som finns lokalt.
Betyg utan träff väntar och prövas igen varje dygn.

## Koppla upp en annan Rådgivare

Båda parter gör samma sak. Du behöver vara systemadministratör.

1. **Rekommendationer → Andra Rådgivare → Nytt.** Fyll i namn och ansvarig. Båda visas för era
   användare.
2. **Ny hämtningsnyckel.** Nyckeln visas en enda gång. Lämna den till motparten på ett säkert
   sätt, inte i samma meddelande som adressen och inte i ett ärendesystem.
3. Fyll i motpartens **Adress** (`https://namn.exempel.se`, ingen sökväg) och den **Nyckel för
   hämtning** som motparten har skapat åt er.
4. Be användarna öppna **Min profil** och slå på delningen. En ny mottagare får inget förrän
   personen har sparat sitt val. Det krävs minst fem bok- eller filmbetyg.
5. Vänta till nästa dygn, eller kör jobben för hand under *Inställningar → Teknik →
   Schemalagda åtgärder*: först **Federation: uppdatera utskicket** hos avsändaren, sedan
   **Federation: hämta från andra Rådgivare** hos mottagaren.

## Kontrollera att det fungerar

| Var | Vad du ska se |
|---|---|
| Posten för motparten | *Senaste kontakt* satt, inget *Senaste fel* |
| Hämtade betyg | Rader, och hur många som hittat ett lokalt verk |
| Andras hämtningar | Motpartens anrop |

| Fel | Trolig orsak |
|---|---|
| 401 | Fel eller spärrad nyckel |
| 403 | Anropet kom inte fram som HTTPS (`proxy_mode`) |
| 429 | Fler än 300 hämtningar på en timme |
| Certifikatfel | Ogiltigt certifikat. Det går inte att stänga av kontrollen |

Effekten på förslagen mäts i `odoo shell`, bara som summor:

```python
env['clio.reco.engine']._federation_measure('book')
```

## Avsluta en koppling

1. **Arkivera posten.** Det ni har hämtat därifrån raderas direkt, era användares ja till parten
   upphör och raderingar av allt ni har skickat läggs i utskicket.
2. **Vänta tills parten har hämtat dem**, normalt inom ett dygn. Posten visar då
   *Raderingarna hämtade*.
3. Spärra sedan nyckeln.

Arkiverar ni om posten igen måste användarna säga ja på nytt.

Har nyckeln läckt: **spärra den direkt** och skapa en ny. Spärrar ni utan att ersätta den får
parten inga raderingar, och det den har fått ligger kvar tills 30 dagar har gått utan kontakt.

## Säkerhetskopior och testkopior

- Efter återställning: tryck **Ny epok** *innan* jobben körs, så laddar mottagarna om allt. Se
  efter om något ja har återupplivats.
- Neutralisera alltid testkopior (`data/neutralize.sql`). Annars uppträder kopian som originalet.

## Ändrar du koden?

Licensen är AGPL-3: användarna ska kunna få koden till det de använder. Peka länken på
beskrivningssidan till ditt eget kodförråd med systemparametern
`clio_reco_federation.source_url`.
