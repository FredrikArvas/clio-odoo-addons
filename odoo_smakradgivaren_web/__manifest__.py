# -*- coding: utf-8 -*-
{
    'name': 'Smakrådgivaren — Webbplats',
    'version': '19.0.1.0.0',
    'summary': 'Startsida, meny och sidfot för smakrådgivaren; innehållet styrs av modulen',
    'author': 'Arvas International AB',
    'website': 'https://github.com/FredrikArvas/clio-odoo-addons/tree/19.0/odoo_smakradgivaren_web',
    'license': 'LGPL-3',
    'category': 'Website',
    'depends': ['website', 'clio_reco_web', 'clio_food', 'clio_food_recipe'],
    'data': [
        'views/homepage.xml',
        'views/layout.xml',
        'data/website_setup.xml',
    ],
    'assets': {
        'web.assets_frontend': ['odoo_smakradgivaren_web/static/src/css/site.css'],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
}
