"""Gömt-bok-testet — ren Python, ingen Odoo.

Göm ett verk som gruppen redan gillar och se var motorn placerar det.
Facit är känt, så träffen går att kontrollera.
"""
from __future__ import annotations

from .engine_core import LIKE_THRESHOLD

# Varför motorn inte kunde placera det gömda verket
MISS_NO_TWINS = 'no_twins'
MISS_UNREAD = 'unread_by_twins'
MISS_NOT_LIKED = 'not_liked_by_twins'


def hide_work(signals_by_person: dict, group, work) -> dict:
    """Kopia av signalerna där gruppen aldrig har sett `work`. Indata ändras inte."""
    group = set(group)
    return {
        person: {w: s for w, s in signals.items() if w != work} if person in group else signals
        for person, signals in signals_by_person.items()
    }


def position_of(works, work) -> int | None:
    """1-baserad plats för `work` i en rankad lista, annars None."""
    for index, candidate in enumerate(works, 1):
        if candidate == work:
            return index
    return None


def popularity_order(signals_by_person: dict, others, excluded) -> list:
    """Jämförelselista utan smaklikhet: flest gillare först, sedan högst snitt."""
    stats: dict = {}
    for person in others:
        for work, signal in signals_by_person.get(person, {}).items():
            if work in excluded:
                continue
            acc = stats.setdefault(work, [0, 0.0, 0])
            acc[0] += signal.score >= LIKE_THRESHOLD
            acc[1] += signal.score
            acc[2] += 1
    liked = [w for w, (likers, _total, _count) in stats.items() if likers]
    return sorted(liked, key=lambda w: (-stats[w][0], -stats[w][1] / stats[w][2], str(w).zfill(12)))


def miss_reason(signals_by_person: dict, twins, work) -> str:
    """Förklarar en miss (anropas bara när verket saknar plats)."""
    if not twins:
        return MISS_NO_TWINS
    if any(work in signals_by_person.get(t.person, {}) for t in twins):
        return MISS_NOT_LIKED
    return MISS_UNREAD
