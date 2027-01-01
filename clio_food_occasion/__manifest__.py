{
    'name': 'Clio Food — Vad åt vi?',
    'version': '19.0.4.1.0',
    'summary': 'Tillfällen med deltagare, foton, rätter och dryck',
    'author': 'Arvas International AB',
    'website': 'https://github.com/FredrikArvas/clio-odoo-addons/tree/19.0/clio_food_occasion',
    'license': 'AGPL-3',
    'category': 'Extra Tools',
    'depends': ['clio_food_recipe'],
    'data': [
        'security/ir.model.access.csv',
        'views/clio_food_beverage_views.xml',
        'views/clio_food_occasion_views.xml',
        'views/portal_templates.xml',
    ],
    'installable': True,
    'auto_install': False,
}
