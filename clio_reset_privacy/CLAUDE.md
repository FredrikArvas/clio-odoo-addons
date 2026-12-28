# clio_reset_privacy — CLAUDE.md

Odoo 19-modul. Ändrar svaret på lösenordsåterställning (`/web/reset_password`)
så att det inte går att avgöra om en e-postadress finns i systemet.

## Varför

Odoo-kärnan (`auth_signup`) kastar `No account found for this login` och visar
felet för användaren.

## Beteende

- POST med login: begäran läggs i kön `clio.reset.request` och försöket loggas med
  IP. Användaren ser alltid "Om adressen finns i systemet har ett meddelande
  skickats till den." Inget uppslag sker i webbförfrågan, så svarstiden är lika.
- Cron "Clio: skicka köade lösenordsåterställningar" (triggas direkt, annars varje
  timme) gör återställningen. Fel loggas och raden tas bort.
- `?signup_email=` tas bort på `/web/reset_password` och `/web/signup`; kärnan
  omdirigerar annars till inloggningen om kontot finns.
- Token-flödet (sätta nytt lösenord) delegeras till kärnan oförändrat.
- Återställning avstängd (`auth_signup.reset_password` = False) → 404 som i kärnan.

## Kräver

Cron måste köra i databasen. I neutraliserade testkopior och där cron stängts av
ligger begäran kvar i kön och inget mail skickas.

## Andra moduler

Gör inga kontospecifika kontroller i en override av `web_auth_reset_password`:
ordningen mellan moduler beror på importordningen. Lägg dem på
`res.users.reset_password` (så gör `odoo_examensbyran_web`).

## Täcks inte

Öppen registrering (`invitation_scope` = b2c): `/web/signup` säger om adressen
redan är registrerad.

## Install

`docker exec odoo19-odoo-1 odoo --database <db> -i clio_reset_privacy --stop-after-init --no-http`

## Tester

`docker exec odoo19-odoo-1 odoo -d <testdb> --test-enable --test-tags /clio_reset_privacy -i clio_reset_privacy --stop-after-init --http-port=8070`
