"""Tester av urvalet till betygskön (pytest, ingen Odoo). Påhittade data."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.queue import GroupWork, select  # noqa: E402


def _common(work, readers=2):
    return GroupWork(work, readers=readers)


def _divisive(work, scores=(1, 3, 5)):
    return GroupWork(work, readers=0, scores=scores)


def test_own_unrated_first_in_given_order():
    assert select([9, 3, 7], [_common(1), _common(2)]) == [9, 3, 7, 1, 2]


def test_three_common_and_two_divisive():
    works = [_common(i, readers=10 - i) for i in range(1, 6)] + [_divisive(20), _divisive(21)]
    assert select([], works) == [1, 2, 3, 20, 21]


def test_thresholds_hide_single_readers_and_few_ratings():
    works = [_common(1, readers=1), GroupWork(2, scores=(1, 5))]
    assert select([], works) == []


def test_agreeing_group_is_not_divisive():
    assert select([], [_divisive(1, (4, 4, 4))]) == []


def test_missing_divisive_is_filled_with_common():
    works = [_common(i) for i in range(1, 8)]
    assert select([], works) == [1, 2, 3, 4, 5]


def test_skipped_return_only_when_nothing_else_is_left():
    assert select([1, 2], [], skip={1}) == [2]
    assert select([1, 2], [], skip={1, 2}) == [1, 2]
