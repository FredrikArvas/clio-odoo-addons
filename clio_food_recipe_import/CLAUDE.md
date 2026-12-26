# clio_food_recipe_import — CLAUDE.md

Hämtar recept från en webbplats till `clio_food_recipe` och håller dem uppdaterade
(Odoo 19, databasen `smakradgivaren`). Första källan: https://paula.n.nu/.

## Struktur

| Del | Fil |
|---|---|
| Sitemap, sidtext, fråga till Claude, kontroll (ren Python) | `lib/scrape.py` |
| Källor, sidor, hämtning och uppdatering | `models/import_source.py` |
| Spårningsfält på receptet | `models/clio_food_recipe.py` |
| Källan Paula och två cron-jobb | `data/import_data.xml` |

Meny **Mat → Receptimport** (Mat-admin). "Hämta nya" lägger jobbet på cron;
resultatet står under fliken Senaste körningen. Annars körs alla källor varje vecka.

Modell: `claude-haiku-5-5`, byts med systemparametern `clio_food_recipe_import.llm_model`.
Nyckel: `ANTHROPIC_API_KEY` (`clio_food_recipe_import.llm_api_key_env`).

## Regler som inte får brytas

- En ingrediensrad måste vara en hel rad på sidan, annars utelämnas receptet.
- Importerade recept är alltid okontrollerade tills en människa bekräftar dem.
- Ett redigerat recept skrivs aldrig över, och recept raderas aldrig.

## Begränsningar

- Ingredienser som bara nämns i löpande text kommer inte med (vildjästen på surdegssidan).
  Ett sådant moment utelämnas och sidan läses om vid varje körning.
- Ingredienser som bara står i tillagningstexten hamnar inte i listan.
- Sidläsningen förutsätter N.nu:s `div.entry-content` och `h2.entry-title`.
  Andra webbplatser kräver en egen läsare.

## Kända saker på paula.n.nu (2026-12-26)

- **Surdegsbrödet** (`/surdeg`): vildjästens ingredienser står i en mening, så Haiku och
  kontrollen kan stoppa hela receptet. Fredrik valde att **inte** ändra kontrollen utan
  lägger in brödet för hand. Loggraden om `/surdeg` varje vecka är därför väntad.
- Ett handinlagt recept är inte kopplat till importen. Läser en senare körning in
  "Surdegsbröd" uppstår en dubblett: arkivera den importerade.
- **Focaccia** (`/enkeljast`): jäst saknas i ingredienslistan på sidan men nämns i texten.
- Utfall vid driftsättningen: 30 recept, 15 sidor utan anmärkning, 1 med.

## Tester

```powershell
python -m pytest clio_food_recipe_import/tests_lib -c clio_food_recipe_import/tests_lib/pytest.ini
```
Odoo-tester körs i en engångsdatabas, se `../clio_reco/CLAUDE.md`.

## Deploy

Endast `smakradgivaren`: merge till `19.0`, `git pull` på servern, `pg_dump` till `/tmp`,
`-i clio_food_recipe_import` första gången (därefter `-u`), omstart av `odoo19-odoo-1`.

## ADR-001 (2026-12-26): egen modul i Odoo, tolkning med Haiku

**Problem:** recept på en webbplats utan struktur ska in och hållas uppdaterade.

**Valt:** egen modul som läser sitemapen, skickar ändrade sidor till Haiku och
kontrollerar svaret mot sidtexten.

**Förkastat:** fasta tolkningsregler (rubrikerna varierar mellan sidorna) och ett
fristående skript i `clio-tools` (egna inloggningsuppgifter och egen schemaläggning).

**Påverkan:** ny modul med två modeller och fyra fält på `clio.food.recipe`.
Serverns Odoo hämtar publika sidor och skickar deras text till Anthropic.
