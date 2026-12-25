"""Rena tester av gömt-bok-testet (pytest, ingen Odoo)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.engine_core import Signal, Twin  # noqa: E402
from lib.hidden_test import (  # noqa: E402
    MISS_NO_TWINS, MISS_NOT_LIKED, MISS_UNREAD,
    hide_work, miss_reason, popularity_order, position_of,
)


def _profile(scores):
    return {w: Signal(s) for w, s in scores.items()}


def _twin(person):
    return Twin(person, 0.5, 5, 0.5, 0.5)


def test_hide_work_only_affects_group_and_keeps_input():
    world = {1: _profile({10: 5, 11: 4}), 2: _profile({10: 5})}
    masked = hide_work(world, [1], 10)
    assert set(masked[1]) == {11}
    assert set(masked[2]) == {10}
    assert set(world[1]) == {10, 11}


def test_position_of_hit_and_miss():
    assert position_of([7, 8, 9], 8) == 2
    assert position_of([7, 8, 9], 1) is None
    assert position_of([], 1) is None


def test_popularity_order_by_likers_then_mean_and_excludes():
    world = {
        2: _profile({100: 5, 101: 4, 102: 5, 103: 2}),
        3: _profile({101: 4, 102: 1}),
    }
    assert popularity_order(world, [2, 3], excluded={999}) == [101, 100, 102]
    assert popularity_order(world, [2, 3], excluded={101}) == [100, 102]
    assert popularity_order(world, [], excluded=set()) == []


def test_miss_reasons():
    world = {2: _profile({100: 2})}
    assert miss_reason(world, [], 100) == MISS_NO_TWINS
    assert miss_reason(world, [_twin(2)], 100) == MISS_NOT_LIKED
    assert miss_reason(world, [_twin(2)], 200) == MISS_UNREAD
