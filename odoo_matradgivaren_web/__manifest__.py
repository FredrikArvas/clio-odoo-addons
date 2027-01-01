{
    'name': 'Matrådgivaren — Webbplats',
    'version': '19.0.1.4.0',
    'summary': 'Publik startsida, meny, sidfot och kontaktsida för matrådgivaren',
    'author': 'Arvas International AB',
    'website': 'https://github.com/FredrikArvas/clio-odoo-addons/tree/19.0/odoo_matradgivaren_web',
    'license': 'AGPL-3',
    'category': 'Website',
    'depends': ['website', 'portal', 'clio_food', 'clio_food_recipe', 'clio_food_occasion', 'clio_magic_login'],
    'data': [
        'views/homepage.xml',
        'views/layout.xml',
        'views/contactus.xml',
        'views/start_page.xml',
        'views/portal_home.xml',
        'data/website_setup.xml',
    ],
    'assets': {
        'web.assets_frontend': ['odoo_matradgivaren_web/static/src/css/site.css'],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
}
