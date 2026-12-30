"""Genreträdet: två nivåer, namn på svenska, struktur lånad ur två standarder.

Film och skönlitteratur följer grupperna för film/drama i ETSI EN 300 468 (DVB,
content_nibble 1). Facklitteraturen följer ämnesområdena i Thema (EDItEUR).
Matchningen sker på genrenamn, eftersom importerna skapar genrer på namn.
"""

# (grupp, standardkod, genrer under gruppen)
GENRE_TREE = (
    ('Drama', 'DVB 1.0', ()),
    ('Deckare & thriller', 'DVB 1.1 · Thema FF, FH',
     ('Deckare', 'Kriminal', 'Mystik', 'Thriller')),
    ('Action, äventyr & krig', 'DVB 1.2 · Thema FJ',
     ('Action', 'Action & Adventure', 'Äventyr', 'Västern', 'Krig', 'Krig & militär',
      'War & Politics')),
    ('Sci-fi, fantasy & skräck', 'DVB 1.3 · Thema FK, FL, FM',
     ('Science fiction', 'Fantasy', 'Sci-Fi & Fantasy', 'Skräck')),
    ('Komedi', 'DVB 1.4 · Thema FU', ('Humor',)),
    ('Melodram & såpa', 'DVB 1.5', ('Soap',)),
    ('Romantik', 'DVB 1.6 · Thema FR', ('Romance',)),
    ('Historiskt drama', 'DVB 1.7 · Thema FV',
     ('Historisk', 'Historisk roman', 'Släktkrönika')),
    ('Skönlitteratur', 'Thema F',
     ('Samtida skönlitteratur', 'Klassiker', 'Poesi', 'Litteraturvetenskap',
      'Religiös skönlitteratur')),
    ('Barn, ungdom & familj', 'DVB 5 · Thema Y',
     ('Familj', 'Kids', 'Animerat', 'Barnbok', 'Barnbok (fakta)', 'Ungdomsbok')),
    ('Dokumentär & verklighet', 'DVB 2', ('Dokumentär', 'Reality', 'Talk')),
    ('Musik & konst', 'DVB 6 · Thema A', ('Music', 'Konst & musik')),
    ('Biografi & memoarer', 'Thema DN', ('Biografi', 'Biografi & sakprosa', 'Memoarer')),
    ('Samhälle & ekonomi', 'Thema J, K',
     ('Samhälle', 'Politik', 'Ekonomi', 'Ledarskap & företag')),
    ('Historia, vetenskap & teknik', 'Thema N, P, U', ('Historia', 'Vetenskap', 'Teknik')),
    ('Religion & filosofi', 'Thema Q', ('Religion', 'Filosofi', 'Andlighet')),
    ('Hälsa & personlig utveckling', 'Thema V', ('Hälsa', 'Självhjälp', 'Psykologi')),
    ('Natur & fritid', 'Thema R, S, W', ('Natur & miljö', 'Sport', 'Resor', 'Trädgård')),
)

GROUP_OF = {child.casefold(): (group, code)
            for group, code, children in GENRE_TREE for child in children}
GROUP_CODES = {group.casefold(): code for group, code, _children in GENRE_TREE}
