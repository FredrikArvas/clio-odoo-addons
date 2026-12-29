"""Deterministisk rekommendationskärna — ingen Odoo, ingen I/O.

Indata är signaler per person och verk. Utdata är en rankad lista med
siffror som motiveringen bygger på. Samma indata ger alltid samma utdata
(sortering bryts på verk-id).

Begrepp
-------
signal      (score 1–5, vikt 0–1). Explicit betyg vikt 1,0, implicit lägre.
normaliserad score minus personens viktade snitt.
grupp       de valda personerna P. Gruppprofilen är medel av P:s
            normaliserade signaler per verk.
tvilling    annan person U med positiv krympt likhet mot gruppen.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

LIKE_THRESHOLD = 4.0


@dataclass(frozen=True)
class Signal:
    score: float
    weight: float = 1.0
    is_explicit: bool = True


@dataclass(frozen=True)
class EngineParams:
    min_overlap: int = 5
    shrinkage: float = 10.0
    pearson_weight: float = 0.6
    min_twin_likes: int = 2
    genre_penalty: float = 0.5
    genre_boost: float = 0.3
    damping: float = 0.05
    wished_boost: float = 0.1
    limit: int = 8


@dataclass
class Twin:
    person: object
    similarity: float
    overlap: int
    pearson: float
    jaccard: float


@dataclass
class Recommendation:
    work: object
    score: float
    liker_count: int
    rater_count: int
    twin_avg: float
    confidence: str
    is_relaxed: bool = False
    shared_counts: list = field(default_factory=list)


# ---------------------------------------------------------------- profiler

def person_mean(signals: dict) -> float:
    """Viktat snitt av en persons signaler (3,0 om tomt)."""
    total_weight = sum(s.weight for s in signals.values())
    if total_weight <= 0:
        return 3.0
    return sum(s.score * s.weight for s in signals.values()) / total_weight


def normalize(signals: dict) -> dict:
    """Returnerar {verk: (normaliserad score, vikt)}."""
    mean = person_mean(signals)
    return {work: (s.score - mean, s.weight) for work, s in signals.items()}


def group_profile(normalized_by_person: dict, persons) -> dict:
    """Viktat medel av gruppens normaliserade signaler per verk."""
    sums: dict = {}
    for person in persons:
        for work, (value, weight) in normalized_by_person.get(person, {}).items():
            acc = sums.setdefault(work, [0.0, 0.0])
            acc[0] += value * weight
            acc[1] += weight
    return {w: (s / wt, min(wt, 1.0)) for w, (s, wt) in sums.items() if wt > 0}


def liked_set(signals: dict) -> set:
    return {w for w, s in signals.items() if s.score >= LIKE_THRESHOLD}


# ---------------------------------------------------------------- likhet

def pearson(a: dict, b: dict, common) -> float:
    """Viktad Pearson på redan normaliserade värden (centrerad kring 0)."""
    num = den_a = den_b = 0.0
    for work in common:
        va, wa = a[work]
        vb, wb = b[work]
        weight = wa * wb
        num += weight * va * vb
        den_a += weight * va * va
        den_b += weight * vb * vb
    if den_a <= 0 or den_b <= 0:
        return 0.0
    return num / math.sqrt(den_a * den_b)


def jaccard(liked_a: set, liked_b: set) -> float:
    union = liked_a | liked_b
    if not union:
        return 0.0
    return len(liked_a & liked_b) / len(union)


def similarity(profile_a: dict, profile_b: dict, liked_a: set, liked_b: set,
               params: EngineParams) -> tuple[float, int, float, float]:
    """Krympt kombinerad likhet. Returnerar (likhet, överlapp, pearson, jaccard)."""
    common = sorted(set(profile_a) & set(profile_b), key=_sort_key)
    overlap = len(common)
    if overlap < params.min_overlap:
        return 0.0, overlap, 0.0, 0.0
    p = pearson(profile_a, profile_b, common)
    j = jaccard(liked_a, liked_b)
    raw = params.pearson_weight * p + (1 - params.pearson_weight) * j
    shrunk = raw * overlap / (overlap + params.shrinkage)
    return shrunk, overlap, p, j


def find_twins(signals_by_person: dict, group, others, params: EngineParams) -> list[Twin]:
    """Tvillingar = andra personer med positiv likhet mot gruppens profil."""
    normalized = {p: normalize(s) for p, s in signals_by_person.items()}
    profile = group_profile(normalized, group)
    group_liked = set()
    for person in group:
        group_liked |= liked_set(signals_by_person.get(person, {}))
    twins = []
    for other in others:
        sig = signals_by_person.get(other, {})
        sim, overlap, p, j = similarity(
            profile, normalized.get(other, {}), group_liked, liked_set(sig), params)
        if sim > 0:
            twins.append(Twin(other, sim, overlap, p, j))
    twins.sort(key=lambda t: (-t.similarity, _sort_key(t.person)))
    return twins


# ---------------------------------------------------------------- rankning

def genre_affinity(normalized_by_person: dict, group, genres_by_work: dict) -> dict:
    """Gruppens snittaffinitet per genre (normaliserat, viktat)."""
    sums: dict = {}
    for person in group:
        for work, (value, weight) in normalized_by_person.get(person, {}).items():
            for genre in genres_by_work.get(work, ()):
                acc = sums.setdefault(genre, [0.0, 0.0])
                acc[0] += value * weight
                acc[1] += weight
    return {g: s / wt for g, (s, wt) in sums.items() if wt > 0}


def rank(signals_by_person: dict, group, twins: list[Twin], candidates,
         genres_by_work: dict, params: EngineParams, wished=None,
         avoided=frozenset()) -> list[Recommendation]:
    """Rankar kandidatverk utifrån tvillingarnas normaliserade signaler.

    `wished` = verk som någon i gruppen har på vill-läsa-listan (liten knuff).
    `avoided` = verk i en genre någon helst inte vill ha: sist, om inte dubbelt
    så många tvillingar som vanligt har gillat verket.
    """
    normalized = {p: normalize(s) for p, s in signals_by_person.items()}
    affinity = genre_affinity(normalized, group, genres_by_work)
    wished = wished or set()
    scored = []
    for work in candidates:
        rec = _score_work(work, twins, signals_by_person, normalized,
                          affinity, genres_by_work, params)
        if rec:
            if work in wished:
                rec.score = round(rec.score + params.wished_boost, 4)
            scored.append(rec)
    scored.sort(key=lambda r: (-r.score, _sort_key(r.work)))
    strict = [r for r in scored if r.liker_count >= params.min_twin_likes]
    def is_demoted(rec):
        return rec.work in avoided and rec.liker_count < 2 * params.min_twin_likes

    wanted = [r for r in strict if not is_demoted(r)]
    if len(wanted) >= params.limit:
        return wanted[:params.limit]
    relaxed = [r for r in scored if 1 <= r.liker_count < params.min_twin_likes]
    for r in relaxed:
        r.is_relaxed = True
        r.confidence = 'low'
    # Stabil sortering: i övrigt står de säkra före de osäkra som förut.
    return sorted(strict + relaxed, key=is_demoted)[:params.limit]


def _score_work(work, twins, signals_by_person, normalized, affinity,
                genres_by_work, params) -> Recommendation | None:
    total = 0.0
    sim_sum = 0.0
    likers = 0
    raw_scores = []
    for twin in twins:
        entry = normalized.get(twin.person, {}).get(work)
        if entry is None:
            continue
        value, weight = entry
        total += twin.similarity * value * weight
        sim_sum += twin.similarity
        raw = signals_by_person[twin.person][work].score
        raw_scores.append(raw)
        if raw >= LIKE_THRESHOLD:
            likers += 1
    if not raw_scores or likers == 0:
        return None
    # Dämpning: fler/starkare tvillingar ⇒ poängen närmar sig deras snitt;
    # en enda svag tvilling ger låg poäng.
    score = total / (sim_sum + params.damping) if sim_sum else 0.0
    genres = genres_by_work.get(work, ())
    known = [affinity[g] for g in genres if g in affinity]
    if known:
        mean_affinity = sum(known) / len(known)
        factor = params.genre_penalty if mean_affinity < 0 else params.genre_boost
        score += factor * mean_affinity
    return Recommendation(
        work=work,
        score=round(score, 4),
        liker_count=likers,
        rater_count=len(raw_scores),
        twin_avg=round(sum(raw_scores) / len(raw_scores), 2),
        confidence=_confidence(likers, sim_sum / len(raw_scores)),
    )


def _confidence(likers: int, mean_sim: float) -> str:
    if likers >= 3 and mean_sim >= 0.3:
        return 'high'
    if likers >= 2:
        return 'medium'
    return 'low'


def _sort_key(value):
    """Stabil sortering oavsett om nycklar är int, str eller Odoo-poster."""
    return (str(type(value)), getattr(value, 'id', value))
