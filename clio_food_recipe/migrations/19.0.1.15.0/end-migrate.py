def migrate(cr, version):
    """Det gamla registret är flyttat. Tabellen har namn och adresser och ska inte bli kvar."""
    cr.execute('DROP TABLE IF EXISTS clio_food_recipe_author CASCADE')
