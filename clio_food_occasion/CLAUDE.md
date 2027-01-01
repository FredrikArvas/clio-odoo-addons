# clio_food_occasion — CLAUDE.md

Tillfälle → rätt → recept, samt dryck och foton (Odoo 19). Menynivån togs bort i 19.0.2.0.0. Bygger på `clio_food_recipe`;
sällskap kommer från `clio_food`. Enbart backoffice (beslut 2027-01-01), portal senare.

- Deltagarna sparas på tillfället. Sällskapen fyller bara på listan.
- En rätt får sakna recept men inte både namn och recept.
- Avläsningen av menykort (`lib/menu_reader.py`) går genom
  `clio.food.ai.settings._call_reader()` i receptmodulen: samma behörighet, nyckel och
  modellval. Den skriver aldrig över det som är ifyllt.
- Dryck är fri text med producent (kontakt) och årgång; koppling till viner i Smakrådgivaren är inte byggd.

Deploy: `-i clio_food_occasion` första gången i `matradgivaren` och `smakradgivaren`.
Tester: Odoo-tester i engångsdatabas, se `../clio_food/CLAUDE.md`.
