{
    'name': 'Mediarådgivaren — Webbplats',
    'version': '19.0.1.3.0',
    'summary': 'Publik startsida, meny, sidfot och kontaktsida för mediarådgivaren',
    'author': 'Arvas International AB',
    'website': 'https://github.com/FredrikArvas/clio-odoo-addons/tree/19.0/odoo_mediaradgivaren_web',
    'license': 'AGPL-3',
    'category': 'Website',
    'depends': ['website', 'clio_reco_web'],
    'data': [
        'views/homepage.xml',
        'views/layout.xml',
        'views/contactus.xml',
        'data/website_setup.xml',
    ],
    'assets': {
        'web.assets_frontend': ['odoo_mediaradgivaren_web/static/src/css/site.css'],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
}
