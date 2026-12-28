# -*- coding: utf-8 -*-
{
    'name': 'Clio Reset Privacy',
    'version': '19.0.1.1.0',
    'summary': 'Password reset does not reveal whether an account exists',
    'author': 'Arvas International AB',
    'website': 'https://github.com/FredrikArvas/clio-odoo-addons/tree/19.0/clio_reset_privacy',
    'license': 'AGPL-3',
    'category': 'Hidden/Tools',
    'depends': ['auth_signup'],
    'data': [
        'security/ir.model.access.csv',
        'data/ir_cron.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
