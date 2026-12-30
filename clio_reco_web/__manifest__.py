{
    'name': 'Clio Reco — Portal',
    'version': '19.0.1.11.0',
    'summary': 'Mediarådgivaren i portalen: förslag på nästa bok, betygsättning och egna uppgifter',
    'author': 'Arvas International AB',
    'website': 'https://github.com/FredrikArvas/clio-odoo-addons/tree/19.0/clio_reco_web',
    'license': 'AGPL-3',
    'category': 'Extra Tools',
    'depends': ['clio_reco', 'portal', 'clio_magic_login'],
    'data': [
        'security/ir.model.access.csv',
        'security/clio_reco_web_rules.xml',
        'views/portal_templates.xml',
        'views/rate_templates.xml',
    ],
    'assets': {
        'web.assets_frontend': ['clio_reco_web/static/src/js/reco_wait.js'],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
}
