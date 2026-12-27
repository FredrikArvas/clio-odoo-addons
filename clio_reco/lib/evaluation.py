"""Systematisk utvärdering av motorn med gömt-bok-testet. Ren Python, ingen Odoo.

Underlaget fryses till en ögonblicksbild utan namn och titlar. Varje verk
tillhör för alltid samma halva: `justering` (välj ändring här) eller
`kontroll` (pröva den valda ändringen en gång).
"""
from __future__ import annotations

import hashlib
import math
import zlib
from dataclasses import asdict, dataclass, field, replace

from . import engine_core, hidden_test, matching

TUNE, CONTROL = 'justering', 'kontroll'
METHODS = ('motor', 'rostning', 'popular')
POOLS = ('alla', 'slakt')
TOP_N = 8
# Samma förval som Odoo-lagret (models/reco_engine.py).
IMPLICIT_SCORE = 4.0
IMPLICIT_WEIGHT = 0.4


@dataclass(frozen=True)
class Variant:
    """En uppsättning inställningar att pröva."""
    method: str = 'motor'
    pool: str = 'alla'
    implicit_weight: float = IMPLICIT_WEIGHT
    changes: dict = field(default_factory=dict)

    def label(self) -> str:
        parts = [f'metod={self.method}', f'grupp={self.pool}']
        if self.implicit_weight != IMPLICIT_WEIGHT:
            parts.append(f'implicit_weight={self.implicit_weight:g}')
        parts += [f'{k}={v:g}' for k, v in sorted(self.changes.items())]
        return ' '.join(parts)


def parse_changes(items: list[str]) -> tuple[float, dict]:
    """['shrinkage=3', 'implicit_weight=1'] → (implicit_weight, ändrade parametrar)."""
    defaults = asdict(engine_core.EngineParams())
    defaults.pop('limit')
    weight, changes = IMPLICIT_WEIGHT, {}
    for item in items:
        name, sep, value = item.partition('=')
        if not sep or (name != 'implicit_weight' and name not in defaults):
            allowed = ', '.join(sorted([*defaults, 'implicit_weight']))
            raise ValueError(f'Okänd ändring {item!r}. Tillåtna: {allowed}')
        if name == 'implicit_weight':
            weight = float(value)
        else:
            changes[name] = type(defaults[name])(value)
    return weight, changes


# ---------------------------------------------------------------- frys

def work_half(title: str, author: str) -> str:
    """Halvan följer boken, inte ögonblicksbilden."""
    _full, main = matching.title_keys(title)
    key = main + '|' + ' '.join(sorted(matching.author_keys(author)))
    return (TUNE, CONTROL)[zlib.crc32(key.encode('utf-8')) % 2]


def _work_id(entry: dict, index: list, halves: dict) -> int:
    """Samma matchning som importen; oklara träffar hålls isär som egna verk."""
    result = matching.match(entry['title'], entry['author'], index)
    if result.decision == 'match':
        return result.work_id
    work_id = len(index) + 1
    index.append(matching.make_key(work_id, entry['title'], entry['author']))
    halves[work_id] = work_half(entry['title'], entry['author'])
    return work_id


def build_snapshot(entries_by_key: dict, family_keys: set) -> dict:
    """{profilnyckel: entries} → ögonblicksbild utan namn och titlar."""
    unknown = family_keys - set(entries_by_key)
    if unknown:
        raise ValueError(f'Släktnycklar utan data: {", ".join(sorted(unknown))}')
    index, halves, persons = [], {}, {}
    order = sorted(entries_by_key, key=lambda k: hashlib.sha256(k.encode('utf-8')).hexdigest())
    for number, key in enumerate(order, 1):
        ratings, wished = {}, set()
        for entry in entries_by_key[key]:
            work_id = _work_id(entry, index, halves)
            if entry['rating']:
                ratings[str(work_id)] = entry['rating']
            elif entry['status'] == 'read':
                ratings.setdefault(str(work_id), None)
            elif entry['status'] == 'to-read':
                wished.add(work_id)
        persons[f'p{number:02d}'] = {
            'family': key in family_keys, 'read': ratings, 'wished': sorted(wished)}
    return {'persons': persons, 'halves': {str(w): h for w, h in halves.items()}}


# ---------------------------------------------------------------- körning

def signals_from(snapshot: dict, implicit_weight: float) -> dict:
    return {
        person: {
            int(w): (engine_core.Signal(float(r), 1.0, True) if r
                     else engine_core.Signal(IMPLICIT_SCORE, implicit_weight, False))
            for w, r in data['read'].items()}
        for person, data in snapshot['persons'].items()
    }


def _vote_order(data: dict, twins: list, read: set) -> list:
    """Alternativ till motorn: summan av likheten hos tvillingar som gillat verket."""
    votes: dict = {}
    for twin in twins:
        for work, signal in data[twin.person].items():
            if work not in read and signal.score >= engine_core.LIKE_THRESHOLD:
                votes[work] = votes.get(work, 0.0) + twin.similarity * signal.weight
    return sorted(votes, key=lambda w: (-votes[w], w))


def _ranking(data: dict, person: str, others: list, wished: set,
             variant: Variant, params) -> list:
    read = set(data[person])
    if variant.method == 'popular':
        return hidden_test.popularity_order(data, others, read)
    twins = engine_core.find_twins(data, [person], others, params)
    if variant.method == 'rostning':
        return _vote_order(data, twins, read)
    candidates = {w for t in twins for w in data[t.person]} - read
    recs = engine_core.rank(data, [person], twins, candidates, {},
                            replace(params, limit=max(1, len(candidates))), wished=wished)
    return [r.work for r in recs]


def evaluate(snapshot: dict, variant: Variant, half: str) -> dict:
    """{(person, verk): plats eller None} för släktens gillade verk i halvan."""
    if variant.method not in METHODS or variant.pool not in POOLS:
        raise ValueError(f'Okänd metod eller grupp: {variant.method}, {variant.pool}')
    persons = snapshot['persons']
    signals = signals_from(snapshot, variant.implicit_weight)
    pool = [p for p in persons if variant.pool == 'alla' or persons[p]['family']]
    params = replace(engine_core.EngineParams(), **variant.changes)
    results = {}
    for person in sorted(p for p in persons if persons[p]['family']):
        others = [p for p in pool if p != person]
        for work in sorted(engine_core.liked_set(signals[person])):
            if snapshot['halves'][str(work)] != half:
                continue
            data = hidden_test.hide_work(
                {p: signals[p] for p in [person, *others]}, [person], work)
            wished = set(persons[person]['wished']) - {work}
            ranked = _ranking(data, person, others, wished, variant, params)
            results[(person, work)] = hidden_test.position_of(ranked, work)
    return results


# ---------------------------------------------------------------- mått

def summarize(results: dict) -> dict:
    tests = len(results)
    found = sum(p is not None for p in results.values())
    top = sum(p is not None and p <= TOP_N for p in results.values())
    return {'tests': tests, 'findable': found / tests if tests else 0.0,
            'top': top / tests if tests else 0.0, 'top_count': top}


def sign_test(wins: int, losses: int) -> float:
    """Tvåsidigt exakt teckentest: chansen för en minst så sned fördelning av slump."""
    total = wins + losses
    if not total:
        return 1.0
    tail = sum(math.comb(total, i) for i in range(min(wins, losses) + 1))
    return min(1.0, 2 * tail / 2 ** total)


def compare(results: dict, reference: dict) -> dict:
    """Försök för försök: topp 8 i den ena men inte i den andra."""
    if set(results) != set(reference):
        raise ValueError('Körningarna gäller olika försök och kan inte jämföras.')

    def hit(position):
        return position is not None and position <= TOP_N

    wins = sum(hit(results[t]) and not hit(reference[t]) for t in results)
    losses = sum(hit(reference[t]) and not hit(results[t]) for t in results)
    return {'wins': wins, 'losses': losses, 'p': sign_test(wins, losses)}
