{
    'name': 'Clio Reco — Portal',
    'version': '19.0.1.0.0',
    'summary': 'Smakrådgivaren i portalen: förslag på nästa bok för inloggade i samma smakgrupp',
    'author': 'Arvas International AB',
    'website': 'https://github.com/FredrikArvas/clio-odoo-addons/tree/19.0/clio_reco_web',
    'license': 'LGPL-3',
    'category': 'Extra Tools',
    'depends': ['clio_reco', 'portal', 'clio_magic_login'],
    'data': [
        'security/ir.model.access.csv',
        'security/clio_reco_web_rules.xml',
        'views/portal_templates.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
