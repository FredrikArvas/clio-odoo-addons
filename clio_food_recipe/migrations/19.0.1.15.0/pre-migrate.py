def migrate(cr, version):
    """author_id pekade på ett eget register. Lägg undan värdena innan fältet byter mål."""
    cr.execute('ALTER TABLE clio_food_recipe DROP CONSTRAINT IF EXISTS clio_food_recipe_author_id_fkey')
    cr.execute('DROP INDEX IF EXISTS clio_food_recipe__author_id_index')
    cr.execute('ALTER TABLE clio_food_recipe RENAME COLUMN author_id TO legacy_author_id')
