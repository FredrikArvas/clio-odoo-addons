# clio_reco_web — CLAUDE.md

Smakrådgivaren i portalen (Odoo 19). `/my/reco`: välj personer ur egna smakgrupper
och genre, få upp till 8 böcker med motivering, markera "Vill läsa".
Motor och integritetsregler: se `../clio_reco/CLAUDE.md`.

## Regler

- Motorn anropas aldrig med `sudo()` — då hoppas `_check_allowed` över.
- Jag ingår alltid i urvalet. Bara gruppmedlemmar listas; okända id:n i formuläret släpps.
- Utan smakgrupp körs varken motor eller LLM.
- Portal får läsa verkstyper och icke-känsliga sammanhang (motorn behöver dem).

## Före aktivering i en databas

1. Sätt `auth_signup.invitation_scope` till `b2b`. Med `b2c` kan vem som helst
   registrera ett portalkonto.
2. Lägg in utgående mejlserver och avsändaradress (magic link).
3. Sätt `web.base.url` till `https://…`.

## Tester

Engångsdatabas på servern, med `--db-filter` (annars avvisar serverns dbfilter den
och alla sidor ger 404):

```bash
odoo -c /etc/odoo/odoo.conf --addons-path=/tmp/reco_web_ci,<ordinarie path> \
     -d reco_web_ci --db-filter='^reco_web_ci$' -i clio_reco_web \
     --test-enable --test-tags /clio_reco_web --stop-after-init \
     --http-port=18079 --gevent-port=18082
```

## Betygsättning och egna uppgifter

- `/my/reco/rate` (kö och sökning), `/my/reco/ratings` (egna betyg), `/my/reco/profile` (egna val),
  `/my/reco/privacy` (publik, utan inloggning; ansvarig Arvas International AB).
- Urval och svar ligger i `clio.reco.queue`; controllern har ingen egen urvalslogik.
- Inget betyg är förvalt. Inget användar-id tas emot från anropet.
- Flikar: smakgruppens kö (egna lästa utan betyg och gruppens verk över trösklarna) och
  "Alla" (hela katalogen, troligast sedd först, genrefilter). Filmflikarna visas först när katalogen har filmer.
- Räknarna: egna betyg och vad som är kvar i den valda fliken.

## Text och köplänk på böcker (2026-12-31)

- Förslag, Betygsätt böcker och Mina betyg visar verkets `description` (hopfälld, utan HTML) och
  `shop_url` märkt "Reklamlänk" (`reco_book_extra`, `clio.media.work._book_extra`).
- Länk ur ISBN: systemparametern `clio_reco.shop_link_template` (börjar med `https://`, innehåller
  `{isbn}`) och `clio_reco.shop_link_name` (butikens namn). Utan mall skapas inga länkar. Mallen är
  spårningslänken från Tradedoublers djuplänksgenerator, med `{isbn}` där numret ska stå.
  En länk skriven för hand på verket går före.
- Tradedoubler har godkänt webbplatsen "Mediagrådgivaren" (3517783). Ansökningarna till Adlibris
  och Bokus väntade 2026-12-31. Hämtning från produktfeed är inte byggd.
- Kontrollera programvillkoren innan text eller bild från en bokhandel sparas.

## Lägga till en bok ur Libris (2026-12-31)

- Boksökningen i Betygsätt visar även tryckta svenska böcker ur Libris som saknas i katalogen.
  Boken skapas först när någon svarar på den (`/my/reco/book/add`, bara ISBN kommer utifrån).
- Film och bok delar mönstret i `clio.reco.catalogue` (sök, filtrera, lägg till) och
  `_save_new` i controllern. En ny källa ärver modellen och fyller i dess metoder.
- Utgåvor utan ISBN och e-böcker visas inte.
- Filmsökningen i Betygsätt visar på samma sätt träffar hos TMDB som saknas i katalogen
  (`/my/reco/film/add`, bara TMDB-id:t kommer utifrån).

## Filmstart och filmtips (`/my/reco/start`, `/my/reco/tips`)

- Tre filmer man gillar (sparas som betyg 5) och två man inte gillar (betyg 2, eller "vill inte se").
- Sökningen visar katalogens filmer och träffar hos TMDB. En film utanför katalogen skapas först
  när någon väljer eller svarar på den (`clio.reco.starter._add`, bara TMDB-id:t kommer utifrån).
- Tipsen är TMDB:s rekommendationer för de gillade, nedviktade av de ogillades. Filmer i katalogen
  först. Rekommendationerna sparas på verket (`tmdb_similar`) i 150 dagar.
- De 20 senaste gillade ger tips och de 5 senaste ogillade väger ner. Motiveringen nämner de
  tre starkaste skälen och hur många fler det finns.
- Bygger inte på smakgruppen: den kräver minst fem gemensamma titlar och tre personer har
  filmbetyg (2026-12-30).
- Affischer utanför katalogen går via `/my/reco/tmdb-poster/`, så att webbläsaren inte anropar TMDB.
- Bara film. Serier och böcker är inte byggda.
- "Inte nu" är förvalt på tips- och betygssidorna och sparas aldrig; titeln står åt sidan under
  besöket. Gör aldrig "inte sett/läst" till förval: det skriver om inlästa läsningar.

## Läs in historik (`/my/reco/import/<goodreads|netflix|storytel>`)

- En uppladdningssida per tjänst. Vägledningen är publika webbplatssidor `/guide/<tjänst>` i
  `views/guide_pages.xml` (noupdate, redigeras i Odoo, visningar spåras med `track`).
- Bara till eget konto, förhandsvisning först, filen sparas inte. Netflix betygsfil tas inte emot:
  den gäller hela kontot.
- Oklara träffar löses av en administratör i backoffice.
- Bilderna i `static/src/img/guide/` är publika: bara maskade bilder. De byggs av
  `bygg_vagledning.py` (Dropbox, Mediarådgivaren/Skärmbilder till vägledning/Vägledning).

`/kom-igang` (webbplatssida) listar stegen i ordning. Första versionen är en statisk sida;
en klickbar guide som visar var man är är önskad senare.

## Var möts vi? (`/my/reco/meet`)

- Venndiagram med en ring per genregrupp, den inloggade och en gruppkamrat (variant A).
  Underlag i `models/reco_venn.py`, ritas i `static/src/js/reco_venn.js`.
- Gillad = eget betyg 4 eller 5. Den andras titlar och genreval lämnas bara ut om personen
  slagit på `reco_show_likes` (av som förval).
- Medietypernas genregrupper står i `MEDIA` och måste stämma med `genre_tree.py`.
- Referens: `reference/reco_venn_skiss.html` är skissen från 2026-12-30 med påhittade
  uppgifter. Den har även variant B (en ring per person och genre), som valdes bort:
  bara tre ringar får plats och överlapp betyder två olika saker. Sparad för senare samtal.

### Läge och nästa steg (2026-12-30)

Driftsatt i `mediaradgivaren` och `smakradgivaren` (19.0.1.14.0). Fredrik har provat sidan och
tycker att den ser bra ut, men att området är mer komplicerat än det verkade först. Nästa steg är
att prova med andra personer (Richard först) för att se vad som behövs, innan mer byggs.

För att en testperson ska se något: vara i samma smakgrupp, ha betygsatt titlar 4 eller 5 som har
genre, och för att visa sina egna slå på delningen under Min profil.

Frågor till testpersonerna:

- Vad tror du att bilden visar? Går överlappen att förstå utan förklaring?
- Ser du snabbt vad ni båda gillar? Hittade du något den andra gillar som du inte visste om?
- Går mönstren att skilja åt på mobilen?
- Vad ville du göra härnäst, men kunde inte?

Kända begränsningar:

- Högst tre genreringar åt gången, och bara två personer.
- Titlar utan genre syns inte (sidan anger antalet). Ungefär var femte bok hade genre 2026-12-30.
- Filmgenrer finns i `mediaradgivaren`, inte i `smakradgivaren`.
- Läsning eller tittning utan betyg räknas inte.

Sparat till senare: läget "Vad ska vi välja?", variant B, och att valet Gillar ska påverka förslagen.

## Film och serier

- `/my/reco?kind=film` ger förslag; genrevalet visas bara för böcker (film saknar genrer).
  Förslagen kräver att fler i smakgruppen har lagt in filmer.
- Affischer och bokomslag serveras av `/my/reco/poster/<id>` (inloggad, bara böcker, film och serier). `sudo()`
  eftersom portalen saknar läsrätt på verken.
- Sidor med filmer måste ange TMDB som källa (mallen `reco_tmdb_credit`), och sidor med
  hämtade bokomslag Open Library (`reco_cover_credit`).

## Grupper och inbjudningar

- `/my/reco/groups`: den som skapar en grupp blir värd. `/my/reco/group/<id>` (bara värden):
  länk, godkänn, ta bort, byt länk, avsluta (arkiverar).
- Väntande ligger i `pending_ids`, aldrig i `member_ids`, så att motorn inte räknar dem.
- `/my/reco/join/<token>`: konto skapas efter bekräftad e-post och ålderskryss, sedan
  väntar personen på värden. Det är ett undantag från `b2b`, liksom sällskapslänken i
  Matrådgivaren; gemensam kod i `clio_magic_login/controllers/link_signup.py`.
- Administratören bjuder in från kontaktkortet eller från Rekommendationer → Personer (egen personlista med "Lägg upp och bjud in").
- Grupper som skapats i backoffice saknar värd. Sätt `host_ids` för att de ska kunna bjuda in.
