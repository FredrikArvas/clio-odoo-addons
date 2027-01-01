def migrate(cr, version):
    """Menynivån tas bort. Rätter under en meny flyttas inte utan läggs in på nytt
    (beslut 2027-01-01). Tillfällen och drycker står kvar."""
    cr.execute('DELETE FROM clio_food_dish')
    cr.execute('UPDATE clio_food_occasion SET dish_names = NULL')
