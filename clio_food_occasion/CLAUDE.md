# clio_food_occasion — CLAUDE.md

Tillfälle → meny → rätt → recept, samt dryck (Odoo 19). Bygger på `clio_food_recipe`;
sällskap kommer från `clio_food`. Enbart backoffice (beslut 2027-01-01), portal senare.

- Deltagarna sparas på tillfället. Sällskapen fyller bara på listan.
- En rätt får sakna recept men inte både namn och recept.
- Dryck är fri text; koppling till viner i Smakrådgivaren är inte byggd.

Deploy: `-i clio_food_occasion` första gången i `matradgivaren` och `smakradgivaren`.
Tester: Odoo-tester i engångsdatabas, se `../clio_food/CLAUDE.md`.
