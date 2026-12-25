"""Går receptet att servera till de här gästerna? (ren Python)

``parents`` är trädet, {item_id: parent_id eller None}. ``contains`` är vad ett
sammansatt födoämne innehåller, {item_id: [item_id]}.
"""


def _ancestors(item_id, parents):
    seen = []
    current = parents.get(item_id)
    while current and current != item_id and current not in seen:
        seen.append(current)
        current = parents.get(current)
    return seen


def expand(item_ids, parents, contains):
    """Ingredienserna plus allt de innehåller, även det familjen innehåller."""
    found, queue = set(), list(item_ids)
    while queue:
        item_id = queue.pop()
        if item_id in found:
            continue
        found.add(item_id)
        for source in [item_id] + _ancestors(item_id, parents):
            queue.extend(contains.get(source, ()))
    return found


def evaluate(item_ids, guest_rules, parents, contains, effective_rule, excluding):
    """Returnera {'blocked': [...], 'check': [...], 'avoid': [...]}.

    blocked: (gäst, item_id, nivå) där en ingrediens är utesluten.
    check:   (gäst, item_id, nivå) där ingrediensen är en hel familj ("nötter")
             och gästen inte tål något i den. Receptet säger inte vilken sort.
    avoid:   (gäst, item_id, 'dislike').
    """
    result = {'blocked': [], 'check': [], 'avoid': []}
    ingredients = expand(item_ids, parents, contains)
    for guest, rules in guest_rules.items():
        for item_id in sorted(ingredients):
            rule = effective_rule(item_id, rules, parents)
            if rule and rule[0] in excluding:
                result['blocked'].append((guest, item_id, rule[0]))
            elif rule and rule[0] == 'dislike':
                result['avoid'].append((guest, item_id, rule[0]))
        for ruled, level in sorted(rules.items()):
            if level in excluding and ruled not in ingredients:
                if ingredients.intersection(_ancestors(ruled, parents)):
                    result['check'].append((guest, ruled, level))
    return result
