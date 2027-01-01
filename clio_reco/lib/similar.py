"""Filmtips ur rekommendationslistor: gillade drar upp, ogillade drar ner. Ingen Odoo."""
from __future__ import annotations

# En träff långt ner i en lista väger mindre än en överst.
POSITION_DECAY = 0.1
DISLIKE_WEIGHT = 0.7


def rank(liked: list[tuple], disliked: list[tuple], min_votes: int = 0) -> list[dict]:
    """``liked`` och ``disliked`` är [(nyckel, [rad]), …]; raderna har 'tmdb_id' och 'votes'.

    Ger raderna från de gillades listor, bäst först, med 'score' och 'because'
    (nycklarna till de gillade titlar som gav tipset, starkast först). Rader vars sammanlagda
    poäng inte är positiv utelämnas.
    """
    found: dict = {}
    for key, rows in liked:
        for position, row in enumerate(rows):
            if row['votes'] < min_votes:
                continue
            entry = found.setdefault(row['tmdb_id'], dict(row, score=0.0, because=[]))
            weight = 1 / (1 + POSITION_DECAY * position)
            entry['score'] += weight
            entry['because'].append((weight, key))
    for _key, rows in disliked:
        for position, row in enumerate(rows):
            entry = found.get(row['tmdb_id'])
            if entry:
                entry['score'] -= DISLIKE_WEIGHT / (1 + POSITION_DECAY * position)
    for entry in found.values():
        # Stabil: lika starka skäl behåller ordningen de kom i.
        entry['because'] = [key for _w, key in sorted(entry['because'], key=lambda b: -b[0])]
    ranked = [entry for entry in found.values() if entry['score'] > 0]
    return sorted(ranked, key=lambda e: (-e['score'], -e['votes'], e['tmdb_id']))
