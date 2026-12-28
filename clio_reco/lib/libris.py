"""ISBN-uppslag i Libris xsearch (Kungliga biblioteket). Ingen Odoo.

Bara ISBN-numret skickas, aldrig namn eller kontouppgifter.
"""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request

URL = 'https://libris.kb.se/xsearch'
USER_AGENT = 'isbn-lookup/1.0'
TIMEOUT = 15

# 'Efternamn, Förnamn, 1950-' / 'Efternamn, Förnamn, 1858-1940' → utan levnadsår
_YEARS_RE = re.compile(r',?\s*(?:ca\s*)?\d{4}\s*-\s*(?:\d{4})?\.?\s*$|,\s*(?:född\s*)?\d{4}\.?\s*$')


def lookup(isbn: str) -> dict | None:
    """{'title', 'author', 'year'} eller None om Libris inte har en författare.

    Nätverksfel släpps vidare så att anroparen kan försöka igen senare.
    """
    query = urllib.parse.urlencode({'query': f'ISBN:{isbn}', 'format': 'json'})
    request = urllib.request.Request(f'{URL}?{query}', headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return parse(json.load(response))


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
