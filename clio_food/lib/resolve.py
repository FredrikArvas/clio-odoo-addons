"""Arvsregeln för födoämnesträdet (ren Python, testas utan Odoo).

``rules`` är en persons egna rader, {item_id: nivå}.
``parents`` är trädet, {item_id: parent_id eller None}.

Fel ska hamna på den säkra sidan: en uteslutande regel längre upp i trädet hävs
bara av ett uttryckligt "tål". Att gilla eller ogilla något häver ingen allergi.
"""

# Strängast först. Ordningen används när flera gäster har regler för samma födoämne.
EXCLUDING = ('allergy', 'intolerance', 'avoid')
TOLERATES = 'ok'
# 'neutral' är ett ställningstagande utan verkan: det går före familjens gillar och
# ogillar, häver ingen uteslutande regel och syns inte i gästlistan.
SOFT = ('dislike', 'like', 'neutral')


def effective_rule(item_id, rules, parents):
    """Gällande regel för ett födoämne som (nivå, item_id där regeln står).

    Returnerar None om personen inte har någon regel för födoämnet eller dess
    familjer.
    """
    soft = None
    current = item_id
    seen = set()
    while current and current not in seen:
        seen.add(current)
        level = rules.get(current)
        if level in EXCLUDING:
            return level, current
        if level == TOLERATES:
            return soft or (level, current)
        if level in SOFT and soft is None:
            soft = level, current
        current = parents.get(current)
    return soft


def exceptions(item_id, rules, parents):
    """Underliggande födoämnen som personen uttryckligen tål trots regeln på item_id."""
    found = []
    for other, level in rules.items():
        if level != TOLERATES:
            continue
        current, seen = parents.get(other), set()
        while current and current not in seen:
            seen.add(current)
            if current == item_id:
                found.append(other)
                break
            if rules.get(current) in EXCLUDING:
                break
            current = parents.get(current)
    return found


def summarize(guest_rules, parents):
    """Sammanställ regler för flera gäster.

    ``guest_rules`` är {gäst: {item_id: nivå}}. Returnerar en lista med dictar
    {section, item_id, guests: [(gäst, nivå, [undantag])]} där section är
    'excluded', 'avoid' eller 'like'. Inom varje rad står strängaste nivån först.
    """
    rows = {}
    for guest, rules in guest_rules.items():
        for item_id in rules:
            rule = effective_rule(item_id, rules, parents)
            if not rule or rule[1] != item_id:
                continue  # raden är överspelad av en strängare familjeregel
            level = rule[0]
            if level in EXCLUDING:
                section, skip = 'excluded', exceptions(item_id, rules, parents)
            elif level == 'dislike':
                section, skip = 'avoid', []
            elif level == 'like':
                section, skip = 'like', []
            else:
                continue
            rows.setdefault((section, item_id), []).append((guest, level, sorted(skip)))

    order = EXCLUDING + SOFT
    return [
        {'section': section, 'item_id': item_id,
         'guests': sorted(guests, key=lambda g: order.index(g[1]))}
        for (section, item_id), guests in rows.items()
    ]
