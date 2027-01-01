# clio_food_occasion — CLAUDE.md

Tillfälle → rätt → recept, samt dryck och foton (Odoo 19). Menynivån togs bort i 19.0.2.0.0. Bygger på `clio_food_recipe`;
sällskap kommer från `clio_food`.

## Portalen (`/my/occasions`, beslut 2027-01-01)

- Ses av deltagarna, den som lade in tillfället och sällskapens värdar (`_visible_domain`).
  Övriga sällskapsmedlemmar ser det inte. Ingen receptbehörighet krävs.
- Alla som ser tillfället ser deltagarnas omdömen, oberoende av matlistans delning.
  Personuppgiftstexten säger det.
- Foton rensas på metadata när de lämnas ut.
- Kommande steg: skaparen och värdarna ändrar deltagare och sällskap och tar bort;
  deltagare ändrar övrigt innehåll. Deltagare väljs ur egna sällskap och tidigare
  bordsgrannar. Därefter chatter, AI-avläsning (egen portalbehörighet) och ändring av
  egna recept; receptgruppen får då betyda "ändra andras recept".

- Deltagarna sparas på tillfället. Sällskapen fyller bara på listan.
- En rätt får sakna recept men inte både namn och recept.
- "Kontrollera recepten" kopierar raderna i "Vad vi åt" till Rätter och kopplar recept efter
  namn (`lib/dish_match.py`). Rader som redan finns tas aldrig bort eller skrivs om.
- Avläsningen av menykort (`lib/menu_reader.py`) går genom
  `clio.food.ai.settings._call_reader()` i receptmodulen: samma behörighet, nyckel och
  modellval. Den skriver aldrig över det som är ifyllt.
- Dryck är ett register (`clio.food.beverage`, menyn Mat → Dryck) med producent, årgång och
  bild. Tillfällets rad väljer ur det och har en egen kommentar. Samma namn, producent och
  årgång är samma dryck. Koppling till viner i Smakrådgivaren är inte byggd.

Deploy: `-i clio_food_occasion` första gången i `matradgivaren` och `smakradgivaren`.
Tester: Odoo-tester i engångsdatabas, se `../clio_food/CLAUDE.md`.
