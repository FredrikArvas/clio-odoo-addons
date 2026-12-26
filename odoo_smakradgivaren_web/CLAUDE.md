# CLAUDE.md — odoo_smakradgivaren_web

## Syfte
Smakrådgivarens webbplats: startsida med de tre tjänsterna, meny, sidhuvud och sidfot.

## Regel
Innehållet ändras **i modulen**, aldrig i webbplatsredigeraren. Då blir prod och
testdatabaser lika. Startsidan ersätter hela `#wrap` i `website.homepage`, så text
som skrivits in i redigeraren försvinner vid nästa uppgradering.

| Vad | Var |
|---|---|
| Startsidan | `views/homepage.xml` |
| Sidfot och Odoo-rad | `views/layout.xml` |
| Namn, språk, logga, meny, dolda sidhuvudsdelar | `models/website.py` (körs vid varje `-u`) |
| Stilar och storlek på portalikoner | `static/src/css/site.css` |

Ikonerna ligger i respektive tjänstemodul (`static/src/img/portal_*.svg`) och
återanvänds på startsidan. En ny tjänst får ett portalkort i sin egen modul och ett
kort i `views/homepage.xml`.

## Beslut
- Sidan är öppen för alla men innehåller inga personuppgifter.
- `auth_signup_uninvited = b2b`: konton skapas bara på inbjudan.

## Test i kopia av prod
`smakradgivaren_t1` är en neutraliserad kopia (inga cron eller utgående mail).
Serverns `dbfilter` kräver `--db-filter='^smakradgivaren_t1$'` för HTTP-testerna.
