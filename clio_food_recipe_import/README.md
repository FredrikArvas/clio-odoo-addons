# Receptimport

Hämtar recept från en webbplats till **Mat → Recept** och håller dem uppdaterade.
Första källan är [paula.n.nu](https://paula.n.nu/).

## Använda

Öppna **Mat → Receptimport** (kräver Mat-admin) och välj källan.

- **Hämta nya** beställer en hämtning, som startar inom någon minut.
- **Senaste körningen** visar vad som hände.
- **Visa recepten** öppnar recepten från källan.

Nya recept är okontrollerade. Gå igenom ingredienserna, koppla rader utan träff och
tryck **Ingredienserna stämmer**.

| Händelse på webbplatsen | Vad importen gör |
|---|---|
| Nytt recept | Skapar det |
| Ändrat recept, inte redigerat här | Uppdaterar det. Ändrade ingredienser tar bort kontrollen. |
| Ändrat recept, redigerat här | Skriver inte över, lägger en notis på receptet |
| Borttaget recept | Raderar inget, märker det "Saknas på webbplatsen" |

## Ändra hur ofta det hämtas

Alla källor hämtas en gång i veckan. Så här ändrar du det (kräver systemadministratör):

1. Slå på utvecklarläget: **Inställningar → Aktivera utvecklarläget**.
2. Öppna **Inställningar → Teknisk → Schemalagda åtgärder**.
3. Öppna **Receptimport: veckans hämtning**.
4. Ändra **Kör var** och vid behov **Nästa körningsdatum**, och spara.

Ändringen ligger kvar när modulen uppgraderas. Stäng inte av
**Receptimport: hämta beställda**, den kör knappen **Hämta nya**.

## Begränsningar

- Ingredienser som bara nämns i tillagningstexten kommer inte med i listan.
- Står ingredienser inne i en mening kan hela receptet utelämnas. Det syns i loggen.
- Bara webbplatser byggda på N.nu kan läsas.

Teknik, tester och kända saker på paula.n.nu: se `CLAUDE.md` i samma mapp.
