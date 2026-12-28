"""Ge handinlagda grupper ett xml-id, så att datafilen inte skapar dubbletter."""
from odoo.addons.clio_food.lib import tree


def migrate(cr, version):
    for xml_name, names in tree.ADOPT.items():
        cr.execute(
            """
            INSERT INTO ir_model_data (module, name, model, res_id, noupdate)
            SELECT 'clio_food', %s, 'clio.food.item', id, TRUE
              FROM clio_food_item
             WHERE lower(name) = ANY(%s)
             ORDER BY array_position(%s, lower(name)::text)
             LIMIT 1
            ON CONFLICT (module, name) DO NOTHING
            """,
            (xml_name, names, names))
