"""Gömt-bok-testet för grupper ("vad ska vi välja tillsammans?"). Ren Python.

Ett verk som minst en medlem gillar göms för hela gruppen. Utöver andelen
träffar mäts om medlemmen med mest avvikande smak får sina verk hittade lika
ofta som övriga.

Strategier: `medel` (motorns samlade profil), `turas` (medlemmarnas egna
listor varvas) och `popular` (mest gillad, utan smaklikhet).
"""
from __future__ import annotations

import hashlib
import itertools
from dataclasses import replace

from . import engine_core, evaluation, hidden_test

STRATEGIES = ('medel', 'turas', 'popular')
MAX_TESTS = 2000


def outlier(signals: dict, group: tuple) -> str:
    """Medlemmen vars smak är minst lik de övrigas. Kräver minst tre."""
    params = engine_core.EngineParams(min_overlap=2)
    normalized = {p: engine_core.normalize(signals[p]) for p in group}
    liked = {p: engine_core.liked_set(signals[p]) for p in group}

    def closeness(person):
        return sum(engine_core.similarity(
            normalized[person], normalized[other], liked[person], liked[other], params)[0]
            for other in group if other != person)

    return min(group, key=lambda p: (closeness(p), p))


def sample_tests(signals: dict, halves: dict, groups: list, half: str, limit: int) -> list:
    """[(grupp, verk)], ett stabilt urval som inte beror på inställningarna."""
    tests = []
    for group in groups:
        liked = set().union(*(engine_core.liked_set(signals[p]) for p in group))
        tests += [(group, w) for w in liked if halves[str(w)] == half]
    tests.sort(key=lambda t: hashlib.sha256(f'{t[0]}|{t[1]}'.encode()).digest())
    return tests[:limit]


def _ranked(data: dict, members: list, others: list, read: set, wished: set, params) -> list:
    """Motorns lista för `members`, utan verk som någon i gruppen har sett."""
    twins = engine_core.find_twins(data, members, others, params)
    candidates = {w for t in twins for w in data[t.person]} - read
    recs = engine_core.rank(data, members, twins, candidates, {},
                            replace(params, limit=max(1, len(candidates))), wished=wished)
    return [r.work for r in recs]


def interleave(lists: list, start: int = 0) -> list:
    """Varvar listorna utan dubbletter; `start` roterar vem som börjar."""
    start %= len(lists) or 1
    ordered = lists[start:] + lists[:start]
    merged = []
    for row in itertools.zip_longest(*ordered):
        merged += [w for w in row if w is not None and w not in merged]
    return merged


def _position(signals: dict, wished_by: dict, group: tuple, others: list, work: int,
              strategy: str, params) -> int | None:
    data = hidden_test.hide_work({p: signals[p] for p in [*group, *others]}, group, work)
    read = set().union(*(data[p] for p in group))
    if strategy == 'popular':
        return hidden_test.position_of(hidden_test.popularity_order(data, others, read), work)
    wished = set().union(*(wished_by[p] for p in group)) - {work}
    if strategy == 'medel':
        ranked = _ranked(data, list(group), others, read, wished, params)
    else:
        ranked = interleave([_ranked(data, [p], others, read, wished_by[p] - {work}, params)
                             for p in group], start=work)
    return hidden_test.position_of(ranked, work)


def evaluate_groups(snapshot: dict, size: int, strategy: str, half: str,
                    variant: evaluation.Variant = evaluation.Variant(),
                    limit: int = MAX_TESTS) -> list[dict]:
    """Ett resultat per försök: plats och om avvikaren/övriga gillar verket."""
    if strategy not in STRATEGIES:
        raise ValueError(f'Okänd strategi: {strategy}')
    persons = snapshot['persons']
    family = sorted(p for p in persons if persons[p]['family'])
    if not 2 <= size <= len(family):
        raise ValueError(f'Gruppstorleken måste vara 2–{len(family)}.')
    signals = evaluation.signals_from(snapshot, variant.implicit_weight)
    wished = {p: set(persons[p]['wished']) for p in persons}
    pool = list(persons) if variant.pool == 'alla' else family
    params = replace(engine_core.EngineParams(), **variant.changes)
    groups = list(itertools.combinations(family, size))
    odd = {g: outlier(signals, g) for g in groups} if size > 2 else {}
    results = []
    for group, work in sample_tests(signals, snapshot['halves'], groups, half, limit):
        likers = {p for p in group if work in engine_core.liked_set(signals[p])}
        others = [p for p in pool if p not in group]
        results.append({
            'position': _position(signals, wished, group, others, work, strategy, params),
            'outlier_likes': odd.get(group) in likers,
            'others_like': bool(likers - {odd.get(group)}),
        })
    return results


def summarize_groups(results: list[dict]) -> dict:
    """Andelar. `outlier`/`others` är None när det inte finns något att mäta."""
    def share(rows):
        hits = [r['position'] is not None and r['position'] <= evaluation.TOP_N for r in rows]
        return sum(hits) / len(hits) if hits else None

    measured = [r for r in results if r['outlier_likes'] or r['others_like']]
    has_odd = any(r['outlier_likes'] for r in results)
    return {
        'tests': len(results),
        'findable': (sum(r['position'] is not None for r in results) / len(results)
                     if results else 0.0),
        'top': share(results) or 0.0,
        'outlier': share([r for r in measured if r['outlier_likes'] and not r['others_like']]),
        'others': share([r for r in measured if r['others_like'] and not r['outlier_likes']])
        if has_odd else None,
    }
