"""Titel- och författarmatchning mellan källor (Goodreads, Notion, Storytel …).

Ingen Odoo. Beslutet för en källrad blir ett av:
  'match'  säker träff på befintligt verk
  'queue'  oklar träff — läggs i granskningskön, skrivs inte som betyg
  'new'    ingen rimlig kandidat — nytt verk skapas
"""
from __future__ import annotations

import difflib
import re
import unicodedata
from dataclasses import dataclass

AUTO_THRESHOLD = 0.92
QUEUE_THRESHOLD = 0.75

_SERIES_RE = re.compile(r'\s*\(([^()]*#\s*[\d.]+[^()]*)\)\s*$')
_KEEP_CHARS = set('åäöæø')


@dataclass(frozen=True)
class WorkKey:
    """Förberäknade nycklar för ett befintligt verk."""
    work_id: int
    title_key: str
    main_key: str
    author_keys: frozenset


@dataclass(frozen=True)
class MatchResult:
    decision: str
    work_id: int | None
    ratio: float
    reason: str


def _fold(text: str) -> str:
    """Gemener, ta bort accenter men behåll å/ä/ö, bara ord och mellanslag."""
    text = (text or '').replace('\xa0', ' ').lower()
    out = []
    for ch in unicodedata.normalize('NFD', text):
        if unicodedata.category(ch) == 'Mn':
            prev = out[-1] if out else ''
            combined = unicodedata.normalize('NFC', prev + ch)
            if combined in _KEEP_CHARS:
                out[-1] = combined
            continue
        out.append(ch)
    text = unicodedata.normalize('NFC', ''.join(out))
    text = text.replace('&', ' och ')
    text = re.sub(r"[^\w\s]", ' ', text)
    return re.sub(r'\s+', ' ', text).strip()


def split_series(title: str) -> tuple[str, str | None, str | None]:
    """'Titel (Serie, #3)' → ('Titel', 'Serie', '3')."""
    title = (title or '').replace('\xa0', ' ').strip()
    m = _SERIES_RE.search(title)
    if not m:
        return title, None, None
    inner = m.group(1)
    series, _, number = inner.rpartition('#')
    return title[:m.start()].strip(), series.strip(' ,') or None, number.strip() or None


def title_keys(title: str) -> tuple[str, str]:
    """(full nyckel, huvudtitel före ':' ) — utan serieangivelse."""
    base, _series, _number = split_series(title)
    full = _fold(base)
    main = _fold(re.split(r'\s*[:;]\s*', base, maxsplit=1)[0])
    return full, main


def author_display(author: str) -> str:
    """'Maas, Sarah J. *' → 'Sarah J. Maas'."""
    author = (author or '').replace('\xa0', ' ').replace('*', '').strip()
    if author.count(',') == 1:
        last, _, first = author.partition(',')
        if first.strip():
            author = f'{first.strip()} {last.strip()}'
    return re.sub(r'\s+', ' ', author).strip()


def author_keys(author: str) -> frozenset:
    """Efternamn för varje upphovsperson ('A & B', 'A och B', 'A, B')."""
    display = author_display(author)
    if not display or _fold(display) in {'okänd', 'unknown', 'antologi'}:
        return frozenset()
    parts = re.split(r'\s*(?:&| och | and |;)\s*', display)
    keys = set()
    for part in parts:
        words = _fold(part).split()
        if words:
            keys.add(words[-1])
    return frozenset(keys)


def make_key(work_id: int, title: str, author: str) -> WorkKey:
    full, main = title_keys(title)
    return WorkKey(work_id, full, main, author_keys(author))


def match(title: str, author: str, index: list[WorkKey]) -> MatchResult:
    """Bästa träff för (titel, författare) i ett index av befintliga verk."""
    full, main = title_keys(title)
    authors = author_keys(author)
    if not full:
        return MatchResult('queue', None, 0.0, 'tom titel')
    best: tuple[float, WorkKey | None, bool] = (0.0, None, False)
    for key in index:
        ratio = _title_ratio(full, main, key)
        author_ok = bool(authors & key.author_keys) if authors and key.author_keys else None
        if author_ok is False:
            ratio *= 0.85
        if ratio > best[0] or (ratio == best[0] and best[1] and key.work_id < best[1].work_id):
            best = (ratio, key, bool(author_ok))
    ratio, key, author_ok = best
    if key is None or ratio < QUEUE_THRESHOLD:
        return MatchResult('new', None, round(ratio, 3), 'ingen kandidat')
    if ratio >= AUTO_THRESHOLD and author_ok:
        return MatchResult('match', key.work_id, round(ratio, 3), 'titel + författare')
    if ratio >= 0.999 and not authors and not key.author_keys:
        return MatchResult('match', key.work_id, round(ratio, 3), 'exakt titel, ingen författare')
    reason = 'författare skiljer' if not author_ok else 'liknande titel'
    return MatchResult('queue', key.work_id, round(ratio, 3), reason)


def _title_ratio(full: str, main: str, key: WorkKey) -> float:
    if full == key.title_key:
        return 1.0
    # Undertitel saknas på ena sidan → nästan säker. Två olika undertitlar
    # med samma huvudtitel (serier) räknas inte här.
    if main and (main == key.title_key or full == key.main_key):
        return 0.95
    # Olika nummer i titeln (del 1 / del 4, 1984 / 1985) = olika verk.
    if _numbers(full) != _numbers(key.title_key):
        return 0.0
    matcher = difflib.SequenceMatcher(None, full, key.title_key)
    if matcher.real_quick_ratio() < QUEUE_THRESHOLD or matcher.quick_ratio() < QUEUE_THRESHOLD:
        return 0.0
    return matcher.ratio()


def _numbers(key: str) -> tuple:
    return tuple(re.findall(r'\d+', key))
