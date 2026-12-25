# clio_reco_web — CLAUDE.md

Smakrådgivaren i portalen (Odoo 19). `/my/reco`: välj personer ur egna smakgrupper
och genre, få upp till 8 böcker med motivering, markera "Vill läsa".
Motor och integritetsregler: se `../clio_reco/CLAUDE.md`.

## Regler

- Motorn anropas aldrig med `sudo()` — då hoppas `_check_allowed` över.
- Jag ingår alltid i urvalet. Bara gruppmedlemmar listas; okända id:n i formuläret släpps.
- Utan smakgrupp körs varken motor eller LLM.
- Portal får läsa verkstyper och icke-känsliga sammanhang (motorn behöver dem).

## Före aktivering i en databas

1. Sätt `auth_signup.invitation_scope` till `b2b`. Med `b2c` kan vem som helst
   registrera ett portalkonto.
2. Lägg in utgående mejlserver och avsändaradress (magic link).
3. Sätt `web.base.url` till `https://…`.

## Tester

Engångsdatabas på servern, med `--db-filter` (annars avvisar serverns dbfilter den
och alla sidor ger 404):

```bash
odoo -c /etc/odoo/odoo.conf --addons-path=/tmp/reco_web_ci,<ordinarie path> \
     -d reco_web_ci --db-filter='^reco_web_ci$' -i clio_reco_web \
     --test-enable --test-tags /clio_reco_web --stop-after-init \
     --http-port=18079 --gevent-port=18082
```

## Kvar

Betygskö, "Min profil" (egna betyg, `reco_show_as_twin`), film.
