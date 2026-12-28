"""Vilka recept ska man få svara på härnäst? (ren Python)

Ett recept är {'id', 'features', 'dish_type', 'popularity'} där ``features`` är
ingrediensernas födoämnen inklusive familjer. ``answers`` är personens svar,
{recept_id: nyckel i WEIGHTS}. Räkningen är deterministisk och använder ingen AI.
"""
import math

# Ett betyg på något man ätit väger mer än en gissning om något man inte ätit.
WEIGHTS = {'like': 1.0, 'ok': 0.3, 'dislike': -1.0, 'tempting': 0.5, 'not_tempting': -0.5}
INGREDIENT_SHARE = 0.6
TYPE_SHARE = 0.4
DISLIKED_PENALTY = 0.3
ROUND_SIZE = 5
# Så många av en omgång tas från annat håll, så att urvalet inte smalnar av.
EXPLORE = 2


def feature_weights(recipes):
    """Ovanliga ingredienser väger mer än sådant som finns i nästan allt."""
    counts = {}
    for recipe in recipes:
        for feature in recipe['features']:
            counts[feature] = counts.get(feature, 0) + 1
    total = len(recipes) + 1
    return {feature: math.log(total / count) for feature, count in counts.items()}


def similarity(a, b, weights):
    union = sum(weights.get(f, 0.0) for f in a['features'] | b['features'])
    shared = sum(weights.get(f, 0.0) for f in a['features'] & b['features'])
    ingredient = shared / union if union else 0.0
    same_type = bool(a['dish_type']) and a['dish_type'] == b['dish_type']
    return INGREDIENT_SHARE * ingredient + TYPE_SHARE * same_type


def scores(recipes, answers, disliked=frozenset()):
    """{recept_id: poäng}: hur lika de är det man gillat, minus det man inte gillat."""
    weights = feature_weights(recipes)
    answered = [r for r in recipes if r['id'] in answers]
    result = {}
    for recipe in recipes:
        total = sum(WEIGHTS[answers[other['id']]] * similarity(recipe, other, weights)
                    for other in answered if other['id'] != recipe['id'])
        value = total / len(answered) if answered else 0.0
        result[recipe['id']] = value - DISLIKED_PENALTY * len(recipe['features'] & disliked)
    return result


def _spread(candidates, seen_types, count, score):
    """Välj ett i taget från den rättyp som hittills förekommit minst."""
    picked, seen = [], dict(seen_types)
    remaining = list(candidates)
    while remaining and len(picked) < count:
        best = min(remaining, key=lambda r: (
            seen.get(r['dish_type'], 0), -score[r['id']], -r['popularity'], r['id']))
        remaining.remove(best)
        picked.append(best)
        seen[best['dish_type']] = seen.get(best['dish_type'], 0) + 1
    return picked


def suggest(recipes, answers, disliked=frozenset(), skip=frozenset(), hidden=frozenset(),
            count=ROUND_SIZE):
    """Id för nästa omgång obesvarade recept.

    ``skip`` är recept som redan visats i den här omgången utan svar. De kommer
    tillbaka först när inget annat finns kvar. ``hidden`` visas aldrig, men svar
    som redan finns på dem räknas.
    """
    score = scores(recipes, answers, disliked)
    open_recipes = [r for r in recipes if r['id'] not in answers and r['id'] not in hidden]
    fresh = [r for r in open_recipes if r['id'] not in skip]
    pool = fresh or open_recipes
    seen_types = {}
    for recipe in recipes:
        if recipe['id'] in answers:
            seen_types[recipe['dish_type']] = seen_types.get(recipe['dish_type'], 0) + 1
    best = []
    if answers:
        ranked = sorted(pool, key=lambda r: (-score[r['id']], -r['popularity'], r['id']))
        best = ranked[:max(count - EXPLORE, 0)]
        for recipe in best:
            seen_types[recipe['dish_type']] = seen_types.get(recipe['dish_type'], 0) + 1
    rest = [r for r in pool if r not in best]
    return [r['id'] for r in best + _spread(rest, seen_types, count - len(best), score)]
