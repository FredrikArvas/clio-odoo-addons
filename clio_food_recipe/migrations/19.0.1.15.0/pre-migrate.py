def migrate(cr, version):
    """author_id pekade på ett eget register. Lägg undan värdena innan fältet byter mål."""
    # Registret kom i 19.0.1.14.0. Den som uppgraderar förbi den versionen har inget att flytta.
    cr.execute("SELECT 1 FROM information_schema.columns "
               "WHERE table_name = 'clio_food_recipe' AND column_name = 'author_id'")
    if not cr.fetchone():
        return
    cr.execute('ALTER TABLE clio_food_recipe DROP CONSTRAINT IF EXISTS clio_food_recipe_author_id_fkey')
    cr.execute('DROP INDEX IF EXISTS clio_food_recipe__author_id_index')
    cr.execute('ALTER TABLE clio_food_recipe RENAME COLUMN author_id TO legacy_author_id')
