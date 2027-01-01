# clio_theme — Odoo 19 modul

Konfigurerbar navabar, sidebar och accentfarg per Odoo-databas.
Anvander CSS custom properties (CSS-variabler) som brygga mellan kompilerad SCSS och runtime-installningar.

## Funktion

SCSS kompileras vid install-tid och kan inte andras under drift.
Losningen: en `<style>`-tagg injiceras i `<head>` vid varje sidinladdning med CSS-variabler
fran databasens installningsrecord. Dessa variabler aasidosaatter SCSS-fallbacks via cascade-ordning
(style-blocket kommer efter link-taggen i dokumentet).

```
Databas-installning (clio.theme.config)
        |
        v
QWeb-template injectar <style> i <head>
        |
        v
CSS-variabel aaersidosaatter SCSS-fallback (samma selektor, senare i cascade)
```

## Färger per databas

Varje databas har en fil i `colors/` med samma namn som databasen, t.ex.
`colors/matradgivaren.json`. Nycklarna är modellens färgfält (`navbar_bg`, `navbar_border`,
`navbar_text`, `sidebar_bg`, `sidebar_text`, `primary_color`), värdena `#RRGGBB`.

Filen läses vid installation och uppgradering av `clio_theme`. Den skrivs till databasen om
posten är tom eller oförändrad sedan förra gången. Färger som någon ändrat i
administrationen ligger kvar. Ny databas: lägg till en fil och kör `-u clio_theme`.

TEST- och STAGING-märkena är hårdkodade i `theme.scss`.

## CSS-variabler

| Variabel             | Element                        | SCSS-fallback        |
|----------------------|--------------------------------|----------------------|
| `--clio-nav-bg`      | Navbar bakgrund                | per databas          |
| `--clio-nav-border`  | Navbar understrecksaccent      | per databas          |
| `--clio-nav-text`    | Navbar text/brand              | #ffffff / per db     |
| `--clio-sidebar-bg`  | Sidebar vaenstermeny bakgrund  | ingen (transparent)  |
| `--clio-sidebar-text`| Sidebar text                   | ingen (arft)         |
| `--clio-primary`     | Akcentfarg (mappar ocksa till) |                      |
|                      | `--o-brand-primary`            |                      |
|                      | `--o-brand-action`             |                      |
|                      | `.btn-primary`                 |                      |
|                      | `.o_form_view label`           |                      |

## Konfiguration

Ga till **Clio -> Temainstaellningar** i Odoo-menyn (krav: systemadmin).

- Ett tomt fält ger Odoos standardfärg.
- Det faar bara finnas **ett** installningsrecord per databas (singleton).
- Andringen slaar igenom direkt vid naesta sidinladdning — ingen omstart kravs.

## Behorighetsmodell

| Aatgard        | Krav               | Var det styrs                          |
|----------------|--------------------|----------------------------------------|
| Laesa CSS-vars | Alla anvandare     | QWeb-template anvander sudo()          |
| Se menyn       | base.group_system  | groups= pa menuitem                    |
| OEppna formulaer| base.group_system | groups_id pa ir.actions.act_window     |
| Redigera faelt | base.group_system  | groups= pa varje field i form view     |
| Skapa record   | base.group_system  | ir.model.access.csv + create()-override|
| Radera record  | base.group_system  | ir.model.access.csv                    |

Singleton-skydd: `create()` i modellen kastar `UserError` om ett record redan finns.

## Filstruktur

```
clio_theme/
|-  __init__.py
|-  __manifest__.py
|-  README.md                        (denna fil)
|-  colors/<databasnamn>.json       (färger per databas)
|-  data/colors.xml                  (läser filen vid -i/-u)
|-  models/
|   |-  __init__.py
|   |-  clio_theme_config.py         (clio.theme.config model)
|-  security/
|   |-  ir.model.access.csv          (lasa=alla, skriva=system)
|-  static/src/scss/
|   |-  theme.scss                   (TEST/STAGING-varningsfärger)
|-  static/src/js/
|   |-  theme_detector.js            (data-db pa body vid JS-laddning)
|-  views/
    |-  templates.xml                (QWeb: data-db pa body + style-injektion)
    |-  theme_config_views.xml       (form, list, action, menuitem)
```

## Upgrade

```bash
docker exec odoo19-odoo-1 odoo -d <db> -u clio_theme --stop-after-init
```

## Beroenden

- `web` (Odoo-kerna)
- Inga externa Python-paket