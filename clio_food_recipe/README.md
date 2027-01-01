# Clio Food — Recept

Recept med ingredienser kopplade till matpreferenserna i `clio_food`, så att man
kan svara på frågan **vad kan jag laga till de här gästerna?** (Odoo 19)

## Vad modulen gör

- Recept med ingredienslista, tillagningstext, källa och bild på rätten
- Matchar ingrediensraderna mot födoämnesträdet
- Foton av receptkort, med AI-avläsning av texten
- Omdömen per person (gillar, okej, gillar inte)
- "Vad kan jag laga?" utifrån gästernas allergier och preferenser

## Använda

### Lägga in ett recept

1. **Mat → Recept → Ny.**
2. Klistra in ingredienslistan, en ingrediens per rad. En rad som börjar med `#`
   eller `//` (rubrik eller förklaring) räknas inte och visas inte i portalen.
3. Tryck **Läs in ingredienser**.
4. Gå igenom raderna. En rad utan träff får ett födoämne eller markeras
   **Inget att spåra**. Ta bort felaktiga träffar och lägg till dem som saknas.
5. Tryck **Ingredienserna stämmer**.

### Upphovsrätt

På varje recept sparas vem som lagt upp det och bilden. Är receptet **ditt eget**
väljer du det och trycker **Intyga**. Byts grunden eller en bild måste det
intygas på nytt. Flera recept: markera dem i listan, ändra fältet och välj
**Åtgärder → Intyga upphovsrätten**.

**Någon annans** recept kan uppladdaren inte intyga. Upphovspersonen godkänner det
själv. Upphovspersonen är en vanlig kontakt, så samma person kan också bjudas in som
användare.

1. Välj **Någon annans** och en **upphovsperson** (en kontakt med e-post) på receptet.
2. Öppna personen under **Mat → Upphovspersoner** och tryck **Skicka länk**.
3. Personen ser sina recept och svarar ja eller nej, utan konto. Svaret kan ändras
   via samma länk. Vid nej får uppladdaren ett meddelande.

Efter ett **nej** visas receptet inte i portalen och föreslås inte. Det finns kvar
i backoffice. Recept utan svar visas tills vidare.

Byts adressen stängs länken och godkännandena tas bort, men ett nej står kvar.
Byts bilden tas godkännandet bort.

**Recept från nätet utan adress att fråga på:** andra ser titel, ingredienser och
länken till originalet. Instruktionerna visas för dem först när du skrivit om dem
med egna ord och kryssat i det. Att byta enstaka ord räcker inte. Fotot visas för
dem först när det är ditt eget.

Den som lagat en rätt kan lägga upp ett eget foto på receptet i portalen, om inget
foto redan syns.

### Läsa av ett receptkort

1. Skapa ett recept och lägg fotot under fliken **Receptkort** (högst fyra bilder,
   till exempel fram- och baksida). Spara.
2. Tryck **Läs av korten**. Ingredienser fylls i, liksom namn och tillagningstext
   om de inte redan är ifyllda.
3. Jämför med kortet och bekräfta enligt ovan.

Ord som inte går att läsa märks `[?]`. Receptet kan inte bekräftas förrän de är
rättade. Avläsningen skriver aldrig över en ifylld ingredienslista.

### Vad kan jag laga?

Välj gäster eller ett sällskap. Recepten delas i tre grupper:

| Grupp | Betyder |
|---|---|
| Inget registrerat krockar | Kontrollerat recept utan känd krock |
| Kontrollera först | Okontrollerat recept, eller en ingrediens som anger en hel familj ("nötter") när en gäst inte tål en viss sort |
| Går inte | Någon gäst har allergi, intolerans eller äter inte något i receptet |

Gäster vars uppgifter inte är bekräftade, eller inte får visas för dig, listas
för sig. Fråga dem.

## Recepten i portalen

På `/my/recipes` kan en inloggad användare söka och läsa recept, se om de krockar
med den egna matlistan och sätta sitt omdöme. Sidan nås också från `/my`.

Portalanvändare ser ingenting förrän de får gruppen **Får se recepten i portalen**
(Inställningar → Användare och företag → Grupper). Interna Mat-användare har den
redan.

"Inget registrerat krockar" visas bara när både receptet och den egna listan är
bekräftade.

## Viktigt om säkerheten

Modulen är ett stöd, ingen garanti.

- Matchningen kan missa. En rad som "pestosås med vitlök" kan ge träff på vitlöken
  men inte på peston. Läs varje rad innan du bekräftar.
- AI-avläsningen kan läsa fel på ett sätt som ser rimligt ut. Jämför alltid med kortet.
- Dolda ingredienser i färdigvaror syns inte. Läs förpackningen.

## Behörighet

| Grupp | Får |
|---|---|
| Matpreferenser (användare) | Recept, omdömen, "Vad kan jag laga?" |
| Mat: AI-avläsning | Knappen **Läs av korten**. Delas ut per person, eftersom varje avläsning kostar pengar |
| Mat: Receptportal | Läsa recept och sätta omdöme på `/my/recipes`. Delas ut per portalanvändare |
| Systemadministratör | Allt ovan och **Mat → AI-modell** |

## AI-modell

Förvalet är **Claude Haiku 5.5**, den enklaste modellen: börja smått och byt upp
bara om den läser fel. Det sparar tokens och energi.

Administratören byter under **Mat → AI-modell**. Listan hämtas från Anthropic.
Varje avläsning noteras i receptets logg med modell och antal tokens.

Bilderna skickas till Anthropics API. Fotografera inget annat än receptet.

## Installation

1. `clio_food` ska finnas.
2. Sätt miljövariabeln `ANTHROPIC_API_KEY` för Odoo (bara för AI-avläsningen).
3. `odoo -d <databas> -i clio_food_recipe` och starta om Odoo.

| Systemparameter | Förval | Betyder |
|---|---|---|
| `clio_food_recipe.llm_model` | `claude-haiku-5-5` | Modell för avläsningen |
| `clio_food_recipe.llm_api_key_env` | `ANTHROPIC_API_KEY` | Miljövariabeln med nyckeln |

## Begränsningar

- Recept kan inte läggas in eller ändras i portalen, och receptkorten visas inte där.
- Ett foto i taget per recept, ingen massuppladdning.
- "Innehåller" på sammansatta födoämnen (till exempel pesto) används för recept,
  inte i gästlistan.

Recept från webbplatser hämtas av en separat modul, `clio_food_recipe_import`.
Teknik och arkitekturbeslut: [CLAUDE.md](CLAUDE.md).
