"""Bokomslag från Open Library på ISBN. Ingen Odoo.

Bara ISBN-numret skickas, aldrig titel eller vem som har läst något.
Open Library vill ha få anrop: ISBN slås upp i grupp, och bara omslag som finns hämtas.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request

BOOKS_URL = 'https://openlibrary.org/api/books'
COVER_URL = 'https://covers.openlibrary.org/b/id/{}-L.jpg?default=false'
USER_AGENT = 'isbn-lookup/1.0'
TIMEOUT = 20
MAX_IMAGE_BYTES = 3 * 1024 * 1024
MIN_IMAGE_BYTES = 1000  # mindre än så är en platshållare
IMAGE_SIGNATURES = (b'\xff\xd8\xff', b'\x89PNG\r\n\x1a\n', b'GIF8')

_ISBN_RE = re.compile(r'\d{9}[\dX]|\d{13}')
_COVER_ID_RE = re.compile(r'/b/id/(\d+)-')


def clean_isbn(value: str) -> str | None:
    """Numret utan streck, eller None om det inte har formen av ett ISBN."""
    isbn = re.sub(r'[\s-]', '', value or '').upper()
    return isbn if _ISBN_RE.fullmatch(isbn) else None


def find_covers(isbns: list[str]) -> dict[str, int]:
    """{isbn: omslags-id} för de utgåvor som har ett omslag.

    Nätverksfel släpps vidare så att anroparen kan försöka igen senare.
    """
    query = urllib.parse.urlencode({
        'bibkeys': ','.join(f'ISBN:{isbn}' for isbn in isbns), 'format': 'json', 'jscmd': 'data'})
    return parse_covers(json.loads(_read(f'{BOOKS_URL}?{query}')))


def parse_covers(payload: dict) -> dict[str, int]:
    found = {}
    for key, book in payload.items():
        match = _COVER_ID_RE.search((book.get('cover') or {}).get('large') or '')
        if match:
            found[key.removeprefix('ISBN:')] = int(match.group(1))
    return found


def cover(cover_id: int) -> bytes | None:
    """Omslaget som bytes, eller None när det saknas eller inte är en riktig bild."""
    try:
        content = _read(COVER_URL.format(int(cover_id)))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise
    is_image = content.startswith(IMAGE_SIGNATURES)
    return content if is_image and MIN_IMAGE_BYTES <= len(content) <= MAX_IMAGE_BYTES else None


def _read(url: str) -> bytes:
    request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return response.read(MAX_IMAGE_BYTES + 1)
