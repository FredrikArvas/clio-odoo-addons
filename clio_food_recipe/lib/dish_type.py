"""Gissa rättyp ur receptets namn (ren Python). En människa rättar vid behov."""

# Ordningen avgör: "smulpaj" är en dessert fast "paj" annars är en huvudrätt,
# och "kanelbulle" är bakverk fast den också är ett bröd.
KEYWORDS = (
    ('starter', ('förrätt',)),
    ('dessert', ('glass', 'sorbet', 'mousse', 'cheesecake', 'efterrätt', 'smulpaj', 'pudding')),
    ('side', ('sylt', 'sill', 'sås', 'röra', 'dressing', 'marmelad')),
    ('baking', ('tårt', 'kaka', 'kakor', 'kaksdeg', 'bulle', 'bullar', 'semlor', 'choux',
                'skorp', 'snittar', 'toppar', 'grottor', 'maräng', 'muffin')),
    ('bread', ('bröd', 'focaccia', 'knäcke', 'scones', 'tortilla', 'fralla', 'frallor',
               'limpa')),
    ('main', ('soppa', 'pizza', 'paj', 'biff', 'bullar', 'baboti', 'gröt', 'gryta', 'lasagne',
              'pasta', 'sallad', 'gratäng')),
)
# Köttbullar och liknande: "bullar" är bakverk bara om det inte är mat.
MAIN_FIRST = ('köttbull', 'fiskbull', 'köttfärs')


def guess(name):
    """Returnera nyckeln för rättypen, eller None om namnet inte säger något."""
    text = (name or '').casefold()
    if any(word in text for word in MAIN_FIRST):
        return 'main'
    for dish_type, words in KEYWORDS:
        if any(word in text for word in words):
            return dish_type
    return None
