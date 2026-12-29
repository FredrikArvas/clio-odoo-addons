"""Rena tester av motorkärnan (pytest, ingen Odoo).

Kör: python -m pytest clio_reco/tests_lib -q
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.engine_core import (  # noqa: E402
    EngineParams, Signal, find_twins, jaccard, normalize, person_mean, rank, Twin,
)

PARAMS = EngineParams(min_overlap=3, shrinkage=2.0, min_twin_likes=1, limit=5)


def _profile(scores, weight=1.0, explicit=True):
    return {w: Signal(s, weight, explicit) for w, s in scores.items()}


def _world():
    """Person 1 = gruppen. 2 = tvilling (samma smak). 3 = motpol. 4 = för lite överlapp."""
    common = {1: 5, 2: 5, 3: 1, 4: 2, 5: 4}
    return {
        1: _profile(common),
        2: _profile({**common, 100: 5, 101: 2}),
        3: _profile({1: 1, 2: 1, 3: 5, 4: 5, 5: 2, 100: 1, 102: 5}),
        4: _profile({1: 5, 103: 5}),
    }


def test_person_mean_and_normalize():
    signals = _profile({1: 5, 2: 3})
    assert person_mean(signals) == 4.0
    assert normalize(signals) == {1: (1.0, 1.0), 2: (-1.0, 1.0)}
    assert person_mean({}) == 3.0


def test_implicit_weight_lowers_influence_on_mean():
    signals = {1: Signal(5, 1.0), 2: Signal(1, 1.0), 3: Signal(4, 0.4, False)}
    assert 3.0 < person_mean(signals) < 3.5


def test_twin_found_antipole_and_low_overlap_excluded():
    twins = find_twins(_world(), [1], [2, 3, 4], PARAMS)
    assert [t.person for t in twins] == [2]
    assert twins[0].overlap == 5
    assert 0 < twins[0].similarity < 1  # krympt


def test_shrinkage_reduces_similarity_with_small_overlap():
    world = _world()
    loose = find_twins(world, [1], [2], EngineParams(min_overlap=3, shrinkage=0.0))
    strict = find_twins(world, [1], [2], EngineParams(min_overlap=3, shrinkage=50.0))
    assert strict[0].similarity < loose[0].similarity


def test_rank_prefers_twin_favourite_and_ignores_antipole_favourite():
    world = _world()
    twins = find_twins(world, [1], [2, 3, 4], PARAMS)
    recs = rank(world, [1], twins, [100, 101, 102, 103], {}, PARAMS)
    assert [r.work for r in recs] == [100]  # 101 gillas inte, 102/103 saknar tvilling
    assert recs[0].liker_count == 1
    assert recs[0].twin_avg == 5.0


def test_min_twin_likes_relaxes_with_low_confidence():
    world = _world()
    params = EngineParams(min_overlap=3, shrinkage=2.0, min_twin_likes=2, limit=5)
    twins = find_twins(world, [1], [2, 3], params)
    recs = rank(world, [1], twins, [100], {}, params)
    assert recs and recs[0].is_relaxed and recs[0].confidence == 'low'


def test_empty_data_gives_no_twins_and_no_recs():
    twins = find_twins({1: {}, 2: {}}, [1], [2], PARAMS)
    assert twins == []
    assert rank({1: {}, 2: {}}, [1], twins, [1, 2], {}, PARAMS) == []


def test_group_profile_with_two_persons():
    world = _world()
    world[5] = _profile({1: 5, 2: 4, 3: 2, 4: 1, 5: 5})
    twins = find_twins(world, [1, 5], [2, 3], PARAMS)
    assert [t.person for t in twins] == [2]


def test_genre_penalty_pushes_disliked_genre_down():
    world = _world()
    world[2] = _profile({1: 5, 2: 5, 3: 1, 4: 2, 5: 4, 100: 5, 104: 5})
    twins = find_twins(world, [1], [2], PARAMS)
    genres = {3: ('skräck',), 4: ('skräck',), 104: ('skräck',), 100: ('drama',)}
    recs = rank(world, [1], twins, [100, 104], genres, PARAMS)
    assert [r.work for r in recs] == [100, 104]
    assert recs[0].score > recs[1].score


def test_liked_genre_breaks_ties_between_equal_twin_scores():
    world = _world()
    world[2] = _profile({1: 5, 2: 5, 3: 1, 4: 2, 5: 4, 100: 5, 105: 5})
    twins = find_twins(world, [1], [2], PARAMS)
    genres = {1: ('deckare',), 2: ('deckare',), 105: ('deckare',), 100: ('drama',)}
    recs = rank(world, [1], twins, [100, 105], genres, PARAMS)
    assert [r.work for r in recs] == [105, 100]


def test_wished_work_gets_small_boost():
    world = _world()
    world[2] = _profile({1: 5, 2: 5, 3: 1, 4: 2, 5: 4, 100: 5, 105: 5})
    twins = find_twins(world, [1], [2], PARAMS)
    recs = rank(world, [1], twins, [100, 105], {}, PARAMS, wished={105})
    assert [r.work for r in recs] == [105, 100]


def test_more_similar_twin_gives_higher_score():
    common = {1: 5, 2: 5, 3: 1, 4: 2, 5: 4}
    world = {1: _profile(common),
             2: _profile({**common, 100: 5}),
             # samma snitt som tvilling 2, men mindre lik gruppen
             3: _profile({1: 5, 2: 4, 3: 2, 4: 2, 5: 4, 101: 5})}
    twins = find_twins(world, [1], [2, 3], PARAMS)
    recs = rank(world, [1], twins, [100, 101], {}, PARAMS)
    by_work = {r.work: r.score for r in recs}
    assert by_work[100] > by_work[101]


def test_ranking_is_deterministic():
    world = _world()
    twins = find_twins(world, [1], [2, 3, 4], PARAMS)
    first = rank(world, [1], twins, [100, 101, 102], {}, PARAMS)
    second = rank(world, [1], twins, [102, 101, 100], {}, PARAMS)
    assert [(r.work, r.score) for r in first] == [(r.work, r.score) for r in second]


def test_jaccard():
    assert jaccard({1, 2}, {2, 3}) == 1 / 3
    assert jaccard(set(), set()) == 0.0


def test_avoided_genre_is_ranked_last_unless_many_like_it():
    params = EngineParams(min_twin_likes=1, limit=5)
    signals = {p: {} for p in ('jag', 'a', 'b')}
    for person in ('a', 'b'):
        signals[person][2] = Signal(5.0, 1.0, True)
    signals['a'][1] = Signal(5.0, 1.0, True)
    signals['a'][3] = Signal(4.0, 1.0, True)
    twins = [Twin(p, 1.0, 5, 1.0, 1.0) for p in ('a', 'b')]

    def order(avoided):
        recs = rank(signals, ['jag'], twins, [1, 2, 3], {}, params, avoided=avoided)
        return [r.work for r in recs]

    assert order({1})[-1] == 1
    assert order({2}) == order(frozenset())  # två gillar: står kvar
