"""Dryckerna flyttas från tillfällets rader till registret."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    cr.execute('SELECT id, name, producer_id, vintage FROM clio_food_drink ORDER BY id')
    for drink_id, name, producer_id, vintage in cr.fetchall():
        beverage = env['clio.food.beverage']._find_or_create(
            name, env['res.partner'].browse(producer_id), vintage)
        env['clio.food.drink'].browse(drink_id).beverage_id = beverage
        # En bild på raden följer med till drycken, om den inte redan har en.
        if not beverage.image:
            env['ir.attachment'].search([
                ('res_model', '=', 'clio.food.drink'), ('res_id', '=', drink_id),
                ('res_field', '=', 'image')]).write(
                    {'res_model': 'clio.food.beverage', 'res_id': beverage.id})
    env.flush_all()
    for column in ('name', 'producer_id', 'vintage'):
        cr.execute(f'ALTER TABLE clio_food_drink DROP COLUMN IF EXISTS {column}')
