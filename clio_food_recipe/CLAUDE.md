# clio_food_recipe — CLAUDE.md

Recept med ingredienser kopplade till födoämnesträdet i `clio_food`, omdömen och
"Vad kan jag laga?" (Odoo 19). Installeras i databasen `smakradgivaren`.
Plan: `PLAN_clio_food_v1.md` (Dropbox `Clio-projekt/Clio-Reco/`). NCC: #reco.

## Struktur

| Del | Fil |
|---|---|
| Recept, ingrediensrader, omdömen | `models/clio_food_recipe.py` |
| Sammansatta födoämnen (`contains_ids`) | `models/clio_food_item.py` |
| "Vad kan jag laga?" | `wizard/clio_food_recipe_choose.py` |
| Omdömen (kanban per recept) | `views/clio_food_recipe_rating_views.xml` |
| Svar, rättyp och vilka recept som står på tur | `models/clio_food_recipe_suggest.py`, `lib/suggest.py`, `lib/dish_type.py` |
| "Betygsätt recept" (backoffice) | `wizard/clio_food_recipe_review.py` |
| Portal `/my/recipes` | `controllers/portal.py`, `views/portal_templates.xml` |
| Tolkning och matchning av text (ren Python) | `lib/ingredients.py` |
| Bedömning mot gästernas regler (ren Python) | `lib/evaluate.py` |
| Extra födoämnen för recept (noupdate) | `data/clio_food_item_data.xml` |

## Receptkort och AI-avläsning

Foton läggs under fliken Receptkort (`clio.food.recipe.card`). "Läs av korten"
kräver gruppen **Mat: AI-avläsning** (`group_clio_food_ai`, system­administratörer får
den automatiskt), eftersom varje avläsning kostar pengar. Fråga och svarstolkning:
`lib/card_reader.py`; anropet: `models/clio_food_recipe_card.py`.

- Direkt HTTP mot Messages API, som i `clio_reco`.
- Modell: förval `claude-haiku-5-5`, den enklaste (Fredriks princip: börja smått,
  spara tokens och miljö). Admin byter under **Mat → AI-modell**; listan hämtas
  från Anthropics Models API. Systemparameter `clio_food_recipe.llm_model`.
  Nyckel: miljövariabeln `ANTHROPIC_API_KEY` (`clio_food_recipe.llm_api_key_env`).
- `effort` och `fallbacks` skickas bara till modeller som tar emot dem.
- Modell och tokenåtgång skrivs i receptets logg, så att modeller kan jämföras.
- Bilderna skickas till Anthropic. Oläsliga ord märks `[?]` och stoppar bekräftelsen.
- Avläsningen skriver aldrig över en ifylld ingredienslista.

## Betygsätt recept

Fem recept i taget, i backoffice (menyn och knappen på personen) och på
`/my/recipes/rate`.

- Har ätit: `rating`. Har inte ätit: `interest` ("lockar"). Ett omdöme gäller före
  gissningen; "inte ätit" tar bort omdömet. `rating` har inget förval.
- "Vill inte svara nu" sparas inte; receptet kan komma tillbaka.
- Första omgången sprids över rättyperna. Därefter tre lika det man gillat och två från
  annat håll. Räkningen är lokal och deterministisk (`lib/suggest.py`), utan AI.
- Recept som krockar med allergi, intolerans eller "äter inte" frågas det inte om.
- `dish_type` gissas ur namnet när det är tomt.

## Portalen

Kräver gruppen `group_clio_food_recipe_portal`, som alla portalkonton får genom
`base.group_portal` (beslut 2027-01-01). Instruktioner och foto för andras recept
styrs ändå av upphovsrättsreglerna nedan. Ingen
modellrätt; rutterna använder `sudo()` och tar aldrig kontaktens id från anropet.
Plan: `PLAN_clio_food_receptportal_v1.md` (Dropbox).

## Upphovsrätt (2026-12-31)

`models/clio_food_recipe_rights.py` (uppladdare, intyg för egna recept, svar),
`models/res_partner_author.py` (upphovspersonen är en kontakt; länk), `controllers/consent.py`
(`/recipe-consent/<token>`). Andras recept godkänns bara via upphovspersonens länk.
Ett nej döljer receptet (`_shown_domain()`; använd den i nya sökningar som visar recept).
Recept utan svar visas tills vidare.

Undantag: recept från nätet utan godkännande och utan adress att fråga på
(`is_restricted`). Andra än uppladdaren ser titel, ingredienser och länk;
instruktionerna bara om de är skrivna med egna ord (`is_own_words`), fotot bara om det
är uppladdarens eget (`image_is_own`). Nya ställen som visar instruktioner eller bild
ska använda `_instructions_for()` och `_shows_image_to()`.

Den som lagat rätten kan lägga upp ett eget foto i portalen när inget foto syns för
andra. Bilden sparas om utan metadata.

## Regler som inte får brytas

- Ett recept utan kontrollerade ingredienser hamnar aldrig under "Inget registrerat krockar".
- Ändrad text eller ändrade rader tar bort kontrollen.
- Matchningen är förslag. Hellre en träff för mycket än en för lite.
- En ingrediens som är en hel familj ("nötter") ger "Kontrollera först" för den som
  inte tål något i familjen.
- Gäster vars lista inte syns eller inte är bekräftad visas som okända.

## Begränsningar

- En rad där bara en del av innehållet känns igen ("pestosås med vitlök") ser löst
  ut. Därför krävs att en människa kontrollerar listan.
- `contains_ids` används bara för recept, inte i gästlistan.
- Portalen kan läsa och svara på recept, inte lägga in recept.

## Tester

```powershell
python -m pytest clio_food_recipe/tests_lib -c clio_food_recipe/tests_lib/pytest.ini
```
Odoo-tester körs i en engångsdatabas, se `../clio_food/CLAUDE.md`. Välj lediga portar
(`--http-port`, `--gevent-port`); andra sessioner kan testa samtidigt.

## Deploy

Alla databaser där modulen är installerad (`matradgivaren`, `smakradgivaren`): merge till `19.0`, `git pull` på servern, `pg_dump` till `/tmp`,
`-i clio_food_recipe` första gången (därefter `-u`), omstart av `odoo19-odoo-1`.

## ADR-001 (2026-12-25): egen modul, klistrad text i stället för val för hand

**Problem:** hur får recepten ingredienser som går att jämföra med gästernas listor?

**Valt:** användaren klistrar in listan, raderna matchas lokalt mot födoämnenas namn
och andra namn, och en människa bekräftar.

**Förkastat:** att välja varje ingrediens för hand (för arbetsamt för att bli gjort)
och AI-tolkning (onödigt i första steget, plan steg 4, infört för receptkort i 19.0.1.1.0). `clio.media.work` återanvänds
inte: omdömena där hör till användare och recept behöver ingredienser.

**Påverkan:** ny modul, ett tillagt fält på `clio.food.item`. Inga ändringar i `clio_food`.
