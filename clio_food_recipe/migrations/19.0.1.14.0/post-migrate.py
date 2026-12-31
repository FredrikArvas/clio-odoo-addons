def migrate(cr, version):
    """Recept som redan finns: den som skapade posten lade upp det."""
    cr.execute('UPDATE clio_food_recipe SET added_by_id = create_uid WHERE added_by_id IS NULL')
