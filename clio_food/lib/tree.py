"""Huvudgrupperna i födoämnesträdet: vad som flyttas när en databas uppgraderas.

Ett födoämne anges med sitt xml-id (innehåller en punkt) eller, för dem som lagts
in för hand i en databas, med sitt namn i gemener. Det som saknas hoppas över.

Regler ärvs nedåt, så en flytt får aldrig ta bort skydd:
- PLACEMENTS ger bara en förälder till födoämnen som saknar en. Deras gamla
  överordnade finns alltså kvar.
- MOVES byter förälder. Den som hade en regel via den gamla föräldern får en egen
  rad på födoämnet.
"""

# Poster som kan finnas sedan tidigare utan xml-id. {xml-namn: [namn i databasen]}
ADOPT = {
    'item_fruit': ['frukt', 'frukt och bär'],
    'item_drinks': ['drycker', 'dryck'],
    'item_spices': ['kryddor'],
    'item_oils': ['oljor'],
    'group_fish_seafood': ['fisk och skaldjur'],
    'group_dairy_eggs': ['mejeri och ägg'],
    'group_cereals': ['spannmål'],
    'group_vegetables': ['grönsaker'],
    'group_nuts_seeds': ['nötter och frön'],
    'group_sweets': ['sött'],
    'group_baking': ['bakning och tillsatser'],
}

# (ny förälder, [födoämnen på toppnivå])
PLACEMENTS = [
    ('clio_food.group_fish_seafood', [
        'clio_food.item_fish', 'clio_food.item_crustaceans', 'clio_food.item_molluscs']),
    ('clio_food.group_dairy_eggs', ['clio_food.item_milk', 'clio_food.item_eggs']),
    ('clio_food.group_cereals', [
        'clio_food.item_gluten', 'ris', 'majs', 'bröd',
        'semper mjölmix', 'semper fin mjölmix']),
    ('clio_food.item_oats', ['skrädmjöl']),
    ('majs', ['majsmjöl']),
    ('clio_food.group_vegetables', [
        'potatis', 'rödbetor', 'bönor', 'clio_food.item_onion', 'clio_food.item_mushroom',
        'clio_food.item_olives', 'clio_food.item_celery', 'clio_food.item_soy',
        'clio_food.item_lupin']),
    ('clio_food.item_fruit', ['kokos']),
    ('clio_food.group_nuts_seeds', ['clio_food.item_nuts', 'clio_food.item_sesame']),
    ('clio_food.item_spices', [
        'clio_food.item_mustard', 'clio_food.item_coriander', 'clio_food.item_chili']),
    ('clio_food.group_sweets', ['socker', 'sötningsmedel', 'choklad', 'vaniljsocker', 'lakrits']),
    ('clio_food.item_drinks', ['clio_food.item_alcohol', 'trocadero', 'vatten', 'shakes']),
    ('clio_food.group_baking', [
        'jäst', 'bakpulver', 'fiberhusk', 'xantangummi', 'clio_food.item_sulphites']),
]

# (födoämne, gammal förälder, ny förälder)
MOVES = [
    ('pumpafrön', 'clio_food.item_nuts', 'clio_food.group_nuts_seeds'),
    ('linfrön', 'clio_food.item_nuts', 'clio_food.group_nuts_seeds'),
    ('glasstabilisaor', 'clio_food.item_spices', 'clio_food.group_baking'),
]

# Dubbletter: (dubblett, födoämnet den slås ihop med)
MERGES = [('mjölkprotein', 'clio_food.item_milk')]

# (nuvarande namn i gemener, nytt namn)
RENAMES = [
    ('frukt', 'Frukt och bär'),
    ('drycker', 'Dryck'),
    ('glasstabilisaor', 'Glasstabilisator'),
    ('vanlijshake', 'Vaniljshake'),
    ('gult ris', 'Gult ris'),
    ('svartpeppar', 'Svartpeppar'),
]
