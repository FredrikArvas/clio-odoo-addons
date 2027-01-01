"""Sammanvägningen av rekommendationslistor (pytest, ingen Odoo). Påhittad data."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib import similar  # noqa: E402


def _rows(*ids, votes=1000):
    return [{'tmdb_id': i, 'votes': votes} for i in ids]


def test_shared_recommendation_comes_first_and_names_both():
    ranked = similar.rank([('A', _rows(1, 2)), ('B', _rows(3, 2))], [])
    assert ranked[0]['tmdb_id'] == 2
    assert ranked[0]['because'] == ['A', 'B']


def test_disliked_pushes_down_and_can_remove():
    ranked = similar.rank([('A', _rows(1, 2))], [('X', _rows(1)), ('Y', _rows(1))])
    assert [r['tmdb_id'] for r in ranked] == [2]


def test_few_votes_are_left_out():
    assert similar.rank([('A', _rows(1, votes=3))], [], min_votes=200) == []


def test_nothing_liked_gives_nothing():
    assert similar.rank([], [('X', _rows(1))]) == []


def test_strongest_reason_is_named_first():
    ranked = similar.rank([('A', _rows(9, 1)), ('B', _rows(1))], [])
    assert {r['tmdb_id']: r['because'] for r in ranked}[1] == ['B', 'A']
