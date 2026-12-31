"""ISBN-uppslag och boksökning i Libris xsearch (Kungliga biblioteket). Ingen Odoo.

Bara ISBN-numret eller sökorden skickas, aldrig namn eller kontouppgifter.
"""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request

from . import matching, openlibrary

URL = 'https://libris.kb.se/xsearch'
USER_AGENT = 'isbn-lookup/1.0'
TIMEOUT = 15
SEARCH_TIMEOUT = 8     # någon väntar på sidan
SEARCH_ROWS = 100      # poster att sålla bland
SEARCH_HITS = 8

# 'Efternamn, Förnamn, 1950-' / 'Efternamn, Förnamn, 1858-1940' → utan levnadsår
_YEARS_RE = re.compile(r',?\s*(?:ca\s*)?\d{4}\s*-\s*(?:\d{4})?\.?\s*$|,\s*(?:född\s*)?\d{4}\.?\s*$')


def lookup(isbn: str) -> dict | None:
    """{'title', 'author', 'year'} eller None om Libris inte har en författare.

    Nätverksfel släpps vidare så att anroparen kan försöka igen senare.
    """
    return parse(_read(f'ISBN:{isbn}', TIMEOUT))


def search(term: str) -> list[dict]:
    """[{'isbn', 'title', 'author', 'year'}]: tryckta böcker på svenska."""
    return parse_hits(_read(term, SEARCH_TIMEOUT, SEARCH_ROWS))[:SEARCH_HITS]


def book(isbn: str) -> dict | None:
    """Boken med detta ISBN, eller None om Libris inte har den på svenska."""
    hits = parse_hits(_read(f'ISBN:{isbn}', TIMEOUT), wanted=isbn)
    return hits[0] if hits else None


def parse_hits(payload: dict, wanted: str = '') -> list[dict]:
    """En rad per titel och författare, den senaste utgåvan.

    Poster utan ISBN eller författare, e-böcker och andra språk tas bort.
    """
    hits = {}
    for record in payload.get('xsearch', {}).get('list', []):
        if record.get('type') != 'book' or 'swe' not in _all(record.get('language')):
            continue
        numbers = [n for n in map(openlibrary.clean_isbn, _all(record.get('isbn'))) if n]
        if wanted:
            numbers = [n for n in numbers if n == wanted]
        title = _first(record.get('title')).split(' : ')[0].strip(' /[].')
        author = matching.author_display(_YEARS_RE.sub('', _first(record.get('creator'))).strip(' ,'))
        if not numbers or not title or not author:
            continue
        year = re.search(r'\d{4}', _first(record.get('date')))
        row = {'isbn': max(numbers, key=len), 'title': title, 'author': author,
               'year': int(year.group()) if year else False}
        key = (matching.title_keys(title)[0], matching.author_keys(author))
        if key not in hits or row['year'] > hits[key]['year']:
            hits[key] = row
    return list(hits.values())


def _read(query: str, timeout: int, rows: int = 10) -> dict:
    address = urllib.parse.urlencode({'query': query, 'format': 'json', 'n': rows})
    request = urllib.request.Request(f'{URL}?{address}', headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def _all(value) -> list[str]:
    return [str(v) for v in value] if isinstance(value, list) else [str(value)] if value else []


def _first(value) -> str:
    return next(iter(_all(value)), '')


def parse(payload: dict) -> dict | None:
    for record in payload.get('xsearch', {}).get('list', []):
        creator = record.get('creator')
        if isinstance(creator, list):
            creator = creator[0] if creator else ''
        author = _YEARS_RE.sub('', creator or '').strip(' ,')
        if not author:
            continue
        title = record.get('title')
        if isinstance(title, list):
            title = title[0] if title else ''
        year = re.search(r'\d{4}', str(record.get('date') or ''))
        return {'title': title or '', 'author': author, 'year': int(year.group()) if year else False}
    return None
