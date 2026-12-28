# clio_reset_privacy — CLAUDE.md

Odoo 19-modul. Ändrar svaret på lösenordsåterställning (`/web/reset_password`)
så att det inte går att avgöra om en e-postadress finns i systemet.

## Varför

Odoo-kärnan (`auth_signup`) kastar `No account found for this login` och visar
felet för användaren. Odoo klassar user enumeration som lågrisk och åtgärdar den
inte i kärnan, så modulen gör det själv.

## Beteende

- POST med login: återställningen körs internt, fel loggas (`_logger.warning`),
  användaren ser alltid "Om adressen finns i systemet har ett meddelande skickats till den."
- Token-flödet (sätta nytt lösenord) och GET delegeras till kärnan oförändrat.
- Återställning avstängd (`auth_signup.reset_password` = False) → 404 som i kärnan.

## Kvar att göra

- Tidsskillnad: mailutskick är synkront, så svarstiden skiljer sig för existerande
  adresser. Kräver köad mail för att åtgärdas helt.
- Examensbyran (`odoo_examensbyran_web/controllers/auth.py`) har en egen override med
  särskilt felmeddelande för konton utan riktig e-post. Den läcker också och bör
  ändras separat.

## Install

Installera i databasen (aiab på app.arvas.international):
`docker exec odoo19-odoo-1 odoo --database aiab -i clio_reset_privacy --stop-after-init --no-http`

## Tester

`docker exec odoo19-odoo-1 odoo -d <testdb> --test-enable -i clio_reset_privacy --stop-after-init`
