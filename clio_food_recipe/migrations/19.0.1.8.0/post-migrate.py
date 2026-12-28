from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['clio.food.item'].with_context(tracking_disable=True)._add_contents()
