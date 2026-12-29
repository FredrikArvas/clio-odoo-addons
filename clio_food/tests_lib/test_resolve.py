"""Rena tester av arvsregeln (pytest, ingen Odoo).

Kör: python -m pytest clio_food/tests_lib -q
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.resolve import effective_rule, exceptions, summarize  # noqa: E402

NUTS, PEANUT, ALMOND, HAZEL, SWEET_ALMOND = 1, 2, 3, 4, 5
PARENTS = {NUTS: None, PEANUT: NUTS, ALMOND: NUTS, HAZEL: NUTS, SWEET_ALMOND: ALMOND}


def test_family_rule_is_inherited():
    assert effective_rule(HAZEL, {NUTS: 'allergy'}, PARENTS) == ('allergy', NUTS)


def test_no_rule_gives_none():
    assert effective_rule(HAZEL, {PEANUT: 'allergy'}, PARENTS) is None


def test_tolerates_lifts_family_rule_for_subtree():
    rules = {NUTS: 'allergy', ALMOND: 'ok'}
    assert effective_rule(ALMOND, rules, PARENTS) == ('ok', ALMOND)
    assert effective_rule(SWEET_ALMOND, rules, PARENTS) == ('ok', ALMOND)
    assert effective_rule(HAZEL, rules, PARENTS) == ('allergy', NUTS)


def test_liking_or_disliking_never_lifts_an_allergy():
    for soft in ('like', 'dislike'):
        rules = {NUTS: 'allergy', ALMOND: soft}
        assert effective_rule(ALMOND, rules, PARENTS) == ('allergy', NUTS)


def test_nearest_excluding_rule_wins():
    rules = {NUTS: 'allergy', PEANUT: 'avoid'}
    assert effective_rule(PEANUT, rules, PARENTS) == ('avoid', PEANUT)


def test_cycle_in_tree_terminates():
    assert effective_rule(1, {}, {1: 2, 2: 1}) is None


def test_exceptions_are_listed_for_the_family():
    rules = {NUTS: 'allergy', ALMOND: 'ok'}
    assert exceptions(NUTS, rules, PARENTS) == [ALMOND]
    assert exceptions(PEANUT, rules, PARENTS) == []


def test_summary_puts_strictest_guest_first():
    rows = summarize({'a': {NUTS: 'avoid'}, 'b': {NUTS: 'allergy', ALMOND: 'ok'}}, PARENTS)
    assert rows == [{'section': 'excluded', 'item_id': NUTS,
                     'guests': [('b', 'allergy', [ALMOND]), ('a', 'avoid', [])]}]


def test_summary_sections_and_overruled_soft_row():
    rows = summarize({'a': {NUTS: 'allergy', HAZEL: 'like'},
                      'b': {PEANUT: 'dislike', ALMOND: 'like'}}, PARENTS)
    assert {(r['section'], r['item_id']) for r in rows} == {
        ('excluded', NUTS), ('avoid', PEANUT), ('like', ALMOND)}


def test_neutral_overrides_family_taste_but_not_exclusion():
    assert effective_rule(HAZEL, {NUTS: 'like', HAZEL: 'neutral'}, PARENTS) == ('neutral', HAZEL)
    assert effective_rule(HAZEL, {NUTS: 'allergy', HAZEL: 'neutral'}, PARENTS) == ('allergy', NUTS)


def test_neutral_is_not_summarized():
    assert summarize({'Anna': {HAZEL: 'neutral'}}, PARENTS) == []
