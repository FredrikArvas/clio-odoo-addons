"""Tolkning av inklistrade ingredienslistor och matchning mot födoämnesträdet.

Ren Python, testas utan Odoo. Träffarna är förslag: en användare kontrollerar
alltid listan innan receptet räknas som kontrollerat. Därför hellre en träff för
mycket (syns och kan tas bort) än en för lite (syns inte).
"""
import re

_WORD = re.compile(r'[a-zåäöéèü]+')
_BULLET = re.compile(r'^\s*(?:[-*•·–]|\d+[.)](?=\s))\s*')

# Ord som inte säger något om innehållet.
_UNITS = {
    'dl', 'msk', 'tsk', 'krm', 'st', 'g', 'kg', 'hg', 'l', 'cl', 'ml', 'ca',
    'port', 'nypa', 'efter', 'smak', 'till', 'och', 'eller', 'en', 'ett',
}
# En rad med bara dessa ord behöver inte kopplas till något födoämne.
_HARMLESS = {'salt', 'flingsalt', 'vatten', 'socker', 'strösocker', 'peppar', 'svartpeppar'}

# Ord i receptet → födoämnets namn i trädet.
_ALIASES = {
    'fläsk': ['fläskkött'],
    'nötfärs': ['nötkött'],
    'blandfärs': ['nötkött', 'fläskkött'],
    'räka': ['räkor'],
    'kräfta': ['kräftor'],
    'mussla': ['musslor'],
}
# Ord som annars skulle ge fel träff: ordet → termer som inte ska räknas.
_FALSE_HITS = {
    'kokosmjölk': {'mjölk'},
    'kokosgrädde': {'grädde'},
    'havremjölk': {'mjölk', 'mjöl'},
    'havregrädde': {'grädde'},
    'sojamjölk': {'mjölk', 'mjöl'},
    'mandelmjölk': {'mjölk', 'mjöl'},
    'jordnötssmör': {'smör'},
    'pepparkorn': {'korn'},
    'vinäger': {'vin'},
    'vinbär': {'vin'},
    'vindruvor': {'vin'},
}


# Bara hela rader kan kommenteras bort. En kommentar sist på en rad skulle kunna
# dölja en ingrediens för matchningen.
_COMMENT_MARKS = ('#', '//')


def _is_comment(raw):
    return _BULLET.sub('', raw).strip().startswith(_COMMENT_MARKS)


def without_comments(text):
    """Textens rader som de står, utan tomma och bortkommenterade."""
    return [raw.strip() for raw in (text or '').splitlines()
            if raw.strip() and not _is_comment(raw)]


def commented_lines(text):
    """De bortkommenterade raderna, utan tecken: så som de kan ha lästs in förut."""
    lines = set()
    for raw in (text or '').splitlines():
        if _is_comment(raw):
            line = _BULLET.sub('', raw).strip().lstrip('#/').strip()
            lines.add(_BULLET.sub('', line))
    return lines - {''}


def split_lines(text):
    """Ingrediensraderna ur inklistrad text, utan punkter, underrubriker och kommentarer."""
    lines = []
    for raw in without_comments(text):
        line = _BULLET.sub('', raw).strip()
        if line and not line.endswith(':'):
            lines.append(line)
    return lines


def _variants(term):
    """Termen själv och dess stam: räkor → räk, hasselnötter → hasselnöt."""
    found = {term}
    if term.endswith('nötter') and term != 'nötter':
        found.add(term[:-len('ter')])
    elif len(term) >= 5 and term.endswith(('or', 'er')) and term != 'nötter':
        stem = term[:-2]
        if not stem.endswith('tt'):
            found.add(stem)
    return found


def build_vocabulary(items):
    """{term: {item_id}} av [(item_id, namn, andra namn)]."""
    vocabulary = {}
    by_name = {}
    for item_id, name, synonyms in items:
        by_name[name.strip().casefold()] = item_id
        terms = (synonyms or '').split(',') + name.split(' och ')
        for term in terms:
            term = term.strip().casefold()
            if len(term) < 3:
                continue
            for variant in _variants(term):
                vocabulary.setdefault(variant, set()).add(item_id)
    for alias, names in _ALIASES.items():
        ids = {by_name[n] for n in names if n in by_name}
        if ids:
            vocabulary.setdefault(alias, set()).update(ids)
    return vocabulary


def _match_word(word, vocabulary):
    skip = _FALSE_HITS.get(word, set())
    if word in vocabulary and word not in skip:
        return set(vocabulary[word])
    found = set()
    # Sammansatta ord: längsta träffen i början och längsta i slutet.
    for fits in (word.startswith, word.endswith):
        terms = [t for t in vocabulary if t not in skip and fits(t)]
        if terms:
            found |= vocabulary[max(terms, key=len)]
    return found


def match_line(line, vocabulary):
    """Födoämnena som raden verkar innehålla."""
    text = line.casefold()
    words = _WORD.findall(text)
    found = set()
    for word in words:
        found |= _match_word(word, vocabulary)
    for term, ids in vocabulary.items():
        if ' ' in term and term in text:
            found |= ids
    return found


def is_harmless(line):
    words = [w for w in _WORD.findall(line.casefold()) if w not in _UNITS]
    return bool(words) and all(w in _HARMLESS for w in words)
