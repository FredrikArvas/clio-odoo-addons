# -*- coding: utf-8 -*-
{
    'name': 'Smakrådgivaren — Installationsprofil',
    'version': '19.0.1.2.0',
    'summary': 'Meta-modul: installerar alla moduler för databasen smakradgivaren',
    'description': """
Smakrådgivaren — Installationsprofil
=====================================
Smakrådgivaren är en tjänst för familjen Arvas: boktips och filmtips utifrån
vad familjemedlemmarna har läst, sett och betygsatt. Ingen kundinstans.

Meta-modulen installerar smakrådgivaren (clio_reco med clio_media) och
matpreferenserna (clio_food) och sätter
svenska och svensk tidszon på interna användare.

Databas: smakradgivaren (https://smakradgivaren.arvas.international).
Personer och läsdata importeras separat med skripten i clio_reco/scripts;
inga personuppgifter finns i den här modulen.
    """,
    'author': 'Arvas International AB',
    'website': 'https://github.com/FredrikArvas/clio-odoo-addons/tree/19.0/odoo_smakradgivaren',
    'license': 'LGPL-3',
    'depends': [
        'clio_reco',   # Smakrådgivaren: betyg, läsningar, grupper, motor och wizard
        'clio_food',   # Matpreferenser och gästlista
        'clio_food_recipe',  # Recept och vad kan jag laga
        'odoo_smakradgivaren_web',  # Webbplatsen; drar även in portalen för boktips
        'web',         # Odoo webbklient (explicit beroende)
    ],
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': True,
    'auto_install': False,
}
