{
    'name': 'Clio Food — Receptimport',
    'version': '19.0.1.0.0',
    'summary': 'Hämtar recept från en webbplats och håller dem uppdaterade',
    'author': 'Arvas International AB',
    'website': 'https://github.com/FredrikArvas/clio-odoo-addons/tree/19.0/clio_food_recipe_import',
    'license': 'LGPL-3',
    'category': 'Extra Tools',
    'depends': ['clio_food_recipe'],
    'data': [
        'security/ir.model.access.csv',
        'views/import_source_views.xml',
        'data/import_data.xml',
    ],
    'installable': True,
    'auto_install': False,
}
