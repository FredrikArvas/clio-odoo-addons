# Clio Reset Privacy

Odoo 19 module. Password reset no longer reveals whether an account exists.

## The problem

Odoo core (`auth_signup`) answers a password reset request with
`No account found for this login` when the address is unknown. Anyone can use
this to check which addresses are registered.

## What the module does

- The visitor always gets the same message:
  *If the address is registered, a message has been sent to it.*
- The web request only queues the reset. Lookup and mail delivery run in a cron
  job, so the response time does not differ between known and unknown addresses.
- `?signup_email=` is ignored on `/web/reset_password` and `/web/signup`. Core
  otherwise redirects to the login page when the account exists.
- Every attempt is logged with the client IP address. Failures are logged on the
  server only.

## Limitations

- **Open sign-up still reveals accounts.** With free sign-up enabled,
  `/web/signup` says that an address is already registered.
- **Cron must be running.** Otherwise requests stay in the queue and no mail is
  sent. This includes neutralized copies of a database.
- **No rate limiting.** Use Odoo's reCAPTCHA or Turnstile integration, or a
  limit in your reverse proxy.
- A module that overrides `web_auth_reset_password` with its own account-specific
  checks can bring the leak back. Put such checks on `res.users.reset_password`.

## Installation

Put the module in your addons path, update the app list and install
*Clio Reset Privacy*. It depends only on `auth_signup`.

## Languages

English, with a Swedish translation (`i18n/sv.po`). The translation is loaded
when Swedish is installed in the database.

## Tests

    odoo -d <test database> -i clio_reset_privacy --test-enable \
        --test-tags /clio_reset_privacy --stop-after-init

## License

AGPL-3. Author: Arvas International AB.
