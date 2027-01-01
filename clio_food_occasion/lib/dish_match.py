"""Vilka recept en rad ur "Vad vi åt" syftar på. Ren Python, testas utan Odoo."""
import re

# En kortare rad än så räcker inte för att peka ut ett recept med längre namn.
_MIN_PARTIAL = 4
# Skiljer rättens delar åt: "köttbullar med potatismos".
_SEPARATOR = re.compile(r'\s+(?:med|och|samt)\s+|[,&+]', re.IGNORECASE)


def _words(text):
    return tuple(re.findall(r'\w+', (text or '').casefold()))


def _contains(words, part):
    size = len(part)
    return bool(size) and any(
        words[i:i + size] == part for i in range(len(words) - size + 1))


def _main(words):
    """Namnet före "med": det tillbehör som nämns efteråt pekar inte ut receptet."""
    return words[:words.index('med')] if 'med' in words else words


def _only(wanted, named):
    """Det enda receptet vars namn innehåller orden, annars inget."""
    if len(' '.join(wanted)) < _MIN_PARTIAL:
        return []
    found = [recipe_id for recipe_id, words in named if _contains(words, wanted)]
    return found if len(found) == 1 else []


def match_recipes(line, recipes):
    """Id på recepten i [(id, namn)] som raden nämner.

    Hela receptnamnet på raden räknas, och flera kan få plats. En del av raden som
    inget helt namn täcker räknas som en del av ett namn, om bara ett recept passar.
    """
    wanted = _words(line)
    named = [(recipe_id, _words(name)) for recipe_id, name in recipes]
    full = [(recipe_id, words) for recipe_id, words in named if _contains(wanted, words)]
    # Det längre namnet vinner: "glass med sylt" är inte också "glass".
    full = [(recipe_id, words) for recipe_id, words in full
            if not any(other != words and _contains(other, words) for _, other in full)]
    found = [recipe_id for recipe_id, _ in full]
    if not found:
        found = _only(wanted, named)
        if found:
            return found
    main_names = [(recipe_id, _main(words)) for recipe_id, words in named]
    for part in _SEPARATOR.split(line or ''):
        words = _words(part)
        if not any(_contains(words, name) or _contains(name, words) for _, name in full):
            found += [i for i in _only(words, main_names) if i not in found]
    return found
