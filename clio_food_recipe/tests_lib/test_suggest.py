"""Rena tester av urvalet och rättypsgissningen (pytest, ingen Odoo)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))

from dish_type import guess  # noqa: E402
from suggest import scores, suggest  # noqa: E402

SUGAR, EGG, CHOCOLATE, BEEF, ONION, FLOUR = range(1, 7)


def recipe(recipe_id, dish_type, *features, popularity=0):
    return {'id': recipe_id, 'dish_type': dish_type, 'features': set(features),
            'popularity': popularity}


RECIPES = [
    recipe(1, 'baking', SUGAR, EGG, CHOCOLATE),
    recipe(2, 'baking', SUGAR, EGG, CHOCOLATE),
    recipe(3, 'baking', SUGAR, EGG),
    recipe(4, 'baking', SUGAR, FLOUR),
    recipe(5, 'main', BEEF, ONION),
    recipe(6, 'main', BEEF, EGG),
    recipe(7, 'bread', FLOUR),
    recipe(8, 'dessert', SUGAR),
    recipe(9, 'side', SUGAR),
]


def test_first_round_is_spread_over_dish_types():
    picked = suggest(RECIPES, {})
    assert len(picked) == 5
    types = [r['dish_type'] for r in RECIPES if r['id'] in picked]
    assert sorted(types) == ['baking', 'bread', 'dessert', 'main', 'side']


def test_liked_recipe_pulls_similar_first_but_keeps_variety():
    picked = suggest(RECIPES, {1: 'like'})
    assert picked[0] == 2
    assert 1 not in picked
    assert any(r['dish_type'] != 'baking' for r in RECIPES if r['id'] in picked)


def test_dislike_pushes_similar_away():
    assert 6 not in suggest(RECIPES, {5: 'dislike', 1: 'like'}, count=3)


def test_disliked_food_lowers_recipe():
    plain = scores(RECIPES, {1: 'like'})
    lowered = scores(RECIPES, {1: 'like'}, disliked={CHOCOLATE})
    assert lowered[2] < plain[2]
    assert lowered[3] == plain[3]


def test_skipped_recipes_return_only_when_nothing_else_is_left():
    first = suggest(RECIPES, {})
    second = suggest(RECIPES, {}, skip=set(first))
    assert not set(first) & set(second)
    assert suggest(RECIPES, {}, skip={r['id'] for r in RECIPES}) == first


def test_hidden_is_never_suggested_but_its_answer_counts():
    assert 2 not in suggest(RECIPES, {1: 'like'}, hidden={2})
    assert suggest(RECIPES, {1: 'like'}, hidden={1})[0] == 2


def test_nothing_left():
    assert suggest(RECIPES, {r['id']: 'ok' for r in RECIPES}) == []


@pytest.mark.parametrize('name, expected', [
    ('Glutenfri smulpaj', 'dessert'), ('Västerbottenpaj', 'main'), ('Köttbullar', 'main'),
    ('Glutenfria kanelbullar', 'baking'), ('Glutenfritt morotsbröd', 'bread'),
    ('Citroncheesecake', 'dessert'), ('Haides Lingonsylt', 'side'), ('Hemligheten', None),
    ('Förrätt med sill', 'starter'),
])
def test_guess_dish_type(name, expected):
    assert guess(name) == expected
