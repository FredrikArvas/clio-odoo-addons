{
    'name': 'Clio Theme',
    'version': '19.0.1.2.0',
    'summary': 'Fargkodad navbar per databas med konfigurerbar fargvaljare',
    'author': 'Arvas International AB',
    'depends': ['web'],
    'data': [
        'security/ir.model.access.csv',
        'views/theme_config_views.xml',
        'views/templates.xml',
        'data/colors.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'clio_theme/static/src/js/theme_detector.js',
            'clio_theme/static/src/scss/theme.scss',
        ],
    },
    'installable': True,
    'auto_install': False,
    'license': 'AGPL-3',
    'website': 'https://github.com/FredrikArvas/clio-odoo-addons/tree/19.0/clio_theme',
}