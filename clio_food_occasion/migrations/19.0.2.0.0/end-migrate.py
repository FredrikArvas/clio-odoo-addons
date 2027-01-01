def migrate(cr, version):
    """Värdena är flyttade."""
    cr.execute('ALTER TABLE clio_food_dish DROP COLUMN IF EXISTS menu_id')
    cr.execute('ALTER TABLE clio_food_occasion DROP COLUMN IF EXISTS place')
    cr.execute('DROP TABLE IF EXISTS clio_food_menu CASCADE')
