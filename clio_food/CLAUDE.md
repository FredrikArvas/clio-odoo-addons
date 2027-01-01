# clio_food — CLAUDE.md

Allergier och matpreferenser på `res.partner`, med födoämnesträd och gästlista
(Odoo 19). Installeras i databasen `smakradgivaren`. Plan: `PLAN_clio_food_v1.md`
och verksamhetsbeskrivningen `CLIO.md` (båda i Dropbox
`Clio-projekt/Clio-Reco/`). NCC: #reco.

Version 19.0.1.17.0 i repot.

## Struktur

| Del | Fil |
|---|---|
| Födoämnesträd | `models/clio_food_item.py`, startlista `data/clio_food_item_data.xml` (noupdate) |
| Preferensrad (person + födoämne + nivå) | `models/clio_food_preference.py` |
| Fält och knappar på kontakten | `models/res_partner.py` |
| Medlemmar (kanban per sällskap) | `views/clio_food_membership_views.xml` |
| Förhandsvisning `/my/preview/<id>/…` (bara systemadministratör, skrivskyddad) | `controllers/portal_preview.py` |
| Gästlista | `wizard/clio_food_guestlist.py` |
| Personlista (Mat → Personer) | `views/clio_food_person_views.xml` |
| Portal `/my/food` (egen lista) | `controllers/portal.py`, `views/portal_templates.xml` |
| Klickbart träd (val, arv, mildring kräver ja) | `models/clio_food_item_prefs.py`, `views/portal_tree_templates.xml`, `static/src/js/food_tree.js` |
| Guiden "Registrera preferenser" (backoffice) | `wizard/clio_food_guide.py`, `views/clio_food_guide_views.xml` |
| Arvsregeln (ren Python) | `lib/resolve.py` |
| Sällskap och medlemskap | `models/clio_food_circle.py`, `security/clio_food_rules.xml` |

## Huvudgrupper (19.0.1.8.0)

Nya huvudgrupper har `is_group` och matchar inte recepttext: matcharen delar namn
vid "och", så "ägg" skulle annars även träffa "Mejeri och ägg". Kryddor, Dryck,
Oljor och Frukt och bär fanns redan och matchar som förut.

Flytten av en befintlig databas styrs av `lib/tree.py` och
`models/clio_food_item_tree.py`. Ett födoämne får aldrig byta förälder utan att
ärvda regler blir egna rader (`_move_keeping_rules`).

## Guiden i backoffice (19.0.1.10.0)

En nivå i trädet i taget, från knappen på personen. Den visar och anropar
`_tree_for` och `_set_level`, och avgör inga regler själv.

- Vanlig sida (`target=current`), inte dialog: knapparna i kortlistan sparar och
  laddar om posten, och rullningsläget ligger kvar.
- Källan väljs en gång och saknar förval. "Personen själv" går inte att välja.
- Kräver att man ser hela listan (`_check_food_visible`). Annars syns inte en ärvd
  allergi, och Gillar skulle släppas igenom.
- Mildringsfrågan säger till när raden har källan "Personen själv". Det är också
  förvalet för rader som skrivs in direkt i listan.
- Guiden bekräftar inte listan.

## Regler som inte får brytas

- Allergi, intolerans och "äter inte" vägs aldrig mot vad andra gillar.
- En uteslutande regel längre upp i trädet hävs **bara** av "Tål". Gillar/ogillar
  på ett underliggande födoämne häver ingenting.
- Tomt "bekräftade" betyder okänt, inte fritt fram.
- Uppgifterna är hälsouppgifter: bara systemadministratörer får gruppen automatiskt,
  inget skrivs i kontaktens chatter och inga personuppgifter läggs i repot.
- Portalanvändare har ingen modellrätt. Rutterna använder `sudo()` och tar aldrig
  kontaktens id från anropet.

## Diskussion per sällskap

`models/clio_food_discussion.py`: en `discuss.channel` av typen `group` per sällskap,
skapad första gången någon öppnar den. Bara värdar och godkända medlemmar **med
konto** (Fredriks val 2026-12-26). Medlemmarna synkas från sällskapet, och en
constraint på `discuss.channel.member` stoppar inbjudningar och gästlänkar förbi det.
Portalanvändare kommer till `/discuss/channel/<id>`.

## Neutral och "går bra om"

`neutral` är ett ställningstagande utan verkan (`resolve.SOFT`): häver ingen regel,
syns inte i gästlistan eller i listan överst på `/my/food`. `ok_blended` och
`ok_flour` gäller bara Ogillar och Äter inte (`FORM_LEVELS`) och släpps när nivån
byts. De visas i gästlistan men ändrar inte receptbedömningen: "Äter inte" spärrar
receptet även om en form går bra.

## Chatter

Alla formulär för sparade poster har chatter. Preferensraderna loggar i sin egen
post; inget om mat spåras till kontaktens logg.

## Samtycke för hälsouppgifter (19.0.1.11.0)

Allergi, intolerans och "Listan stämmer i dag" kräver personens eget samtycke
(`res.partner.food_consent_date`). Det lämnas bara på `/my/food`; ingen annan kan
sätta fältet. Kontrollen sitter i `_set_level` och i preferensens `create`/`write`
(för icke-sudo). Återkallelse tar bort allergi- och intoleransraderna och
bekräftelsen, så att listan räknas som okänd. Ändras samtyckestexten ska
`CONSENT_VERSION` höjas. Personuppgiftssidan: `/my/food/privacy`.

## Sällskap (delning)

Varje medlem väljer per sällskap om namn och matlista ska synas (förval nej).
`visibility`: `hosts` (förval) eller `members`. Efter `end_date` syns inget.

- Bara personen själv eller en Mat-administratör kan slå på delningen.
- Fler värdar eller byte till `members` nollställer all delning.
- Det man inte får se räknas som **okänt** i gästlistan, aldrig som riskfritt.
- Synlighetsregeln finns på två ställen och måste hållas lika: record rule
  (`clio_food_rules.xml`) och `clio.food.circle._can_view_lists`.

I portalen kan vem som helst skapa ett sällskap och blir då värd. Andra går med
via `invite_token`-länken och blir medlemmar direkt (ADR-003). `is_pending` finns
kvar för äldre förfrågningar och för rader som sätts så i backoffice; väntande ser inget
och räknas inte som medlemmar (gäller både record rules och portalrutter).

## Konto via sällskapslänken (ADR-002, 2026-12-29)

`controllers/portal_join.py`: den som saknar konto kan lägga upp ett från ett
sällskaps länk. Fredriks beslut; i övrigt är självregistreringen stängd (`b2b`).
Kontot skapas först efter klick i ett mejl (bevisad adress), får bara portalgruppen
(inte recepten), blir en ny kontakt (ett befintligt personkort kopplas inte, så att
en felskriven adress aldrig ger någon annans hälsouppgifter) och blir medlem direkt.
Högst 30 mejl per dygn.
Länkflödet (signerad nyckel, dagsgräns, utskick) ligger i
`clio_magic_login/controllers/link_signup.py` och delas med smakgrupperna i `clio_reco_web`.
Konto och utskick går genom `res.users` i `clio_magic_login`
(`_create_portal_user`, `_send_magic_link`, `_send_access_mail`), samma kod som
"Lägg upp och bjud in". Nya inbjudningsvägar ska använda dem; vem som får bjuda in
och med vilka behörigheter kontrolleras hos anroparen. "Byt länk" stänger även utskickade mejl.

## ADR-003 (2027-01-01): länken är inbjudan, och guiden /my/food/start

**Problem:** värden delar en länk i en gruppchatt; att sedan godkänna var och en är ett
andra ja, och gästen kunde inte dela sin lista förrän det skett.

**Valt (Fredrik):** den som går med via länken blir medlem direkt, i alla sällskap. Länken
gäller tills värden stänger den (`invite_closed`, nyckeln kastas) eller till och med
`invite_expires`. Efter anslutningen körs guiden `/my/food/start`, som slutar i
receptbetygen (`clio_food_recipe/controllers/portal_start.py`).

**Förkastat:** godkännande per person, och godkännande bara där alla medlemmar ser listorna.

**Påverkan (säkerhet):** länken kan skickas vidare. Den som får den och har en fungerande
e-postadress blir medlem, och i sällskap med `members` ser den delade matlistor, även
hälsouppgifter. Delningen är fortfarande förvald nej, och texten vid kryssrutan säger att
även senare medlemmar ser listan. Värden kan ta bort medlemmar och stänga länken.

Guiden har inga egna regler: `_set_level`, samtycket och den egna delningen gäller. Den
bekräftar listan bara med samtycke och delar bara när rutan är ikryssad.

## Behörighet

`group_clio_food_user` (ger även `base.group_partner_manager`) och
`group_clio_food_manager`. `base.group_system` impliceras till manager.
Portalen kräver ingen grupp: alla inloggade sköter sin egen kontakt.

## Nya födoämnen

Förslagen i "Saknas något?" kommer ur `lib/suggestions.py`; det som redan finns visas inte.

Portalanvändare kan lägga till födoämnen (`is_user_added`); samma namn eller annat
namn återanvänds. Utan familj träffas det inte av någon familjeallergi, så
administratören bör gå igenom filtret "Tillagda i portalen".

## Fallgropar

- Appen öppnar första undermenyn. Den måste vara en lista, inte en `target=new`-wizard
  (testas i `test_first_menu_is_a_list`).
- Personvyerna på `res.partner` har `priority` 99 så att kontaktappens vyer förblir standard.
- Startlistan är `noupdate`: ändringar i XML-filen når inte redan installerade databaser.

## Deploy

Endast `smakradgivaren`: merge till `19.0`, `git pull` på servern, `pg_dump` till `/tmp`,
`-u clio_food`, omstart av `odoo19-odoo-1` (se `../CLAUDE.md`).

## Tester

```powershell
python -m pytest clio_food/tests_lib
```
Odoo-tester (`tests/`) körs i en engångsdatabas, se `../clio_reco/CLAUDE.md`. Portaltesterna
kräver HTTP (inte `--no-http`) och `--db-filter`. Ta bort databasen med `dropdb --force`:
containerns cron kopplar upp sig mot alla databaser.

## ADR-001 (2026-12-25): egen modul, inte utbyggnad av clio_reco

**Problem:** var ska matpreferenserna ligga?

**Valt:** `clio_food`, beroende på `base`, `mail` och `portal`.

**Förkastat:** att bygga ut `clio_reco`. Den bygger på `res.users` (middagsgäster
har sällan konton) och är även installerad i `examensbyran`, där hälsouppgifter
inte hör hemma.

**Påverkan:** `odoo_smakradgivaren` får beroendet `clio_food`. Inga ändringar i
befintliga modeller utöver två fält på `res.partner`.
