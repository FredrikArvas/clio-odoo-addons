"""Goodreads egen bibliotekscsv (Export Library) → en post per bok. Ingen Odoo.

Exporten gäller det egna kontot och har författare, ISBN, betyg, läsdatum och
hyllor. Den saknar konto-id, så filen kan inte knytas till en person.
Recensioner och privata anteckningar läses inte.
"""
from __future__ import annotations

import csv
import io
from datetime import datetime

from .parsers import GOODREADS_SHELF_STATUS

REQUIRED = ('Book Id', 'Title', 'Author', 'ISBN13', 'My Rating', 'Exclusive Shelf')


class GoodreadsError(ValueError):
    """Filen går inte att tolka. Texten visas för användaren."""


def parse(content: bytes) -> list[dict]:
    """CSV-innehåll → poster för importtjänsten.

    Formatet lämnas okänt: Goodreads anger utgåvan som råkade väljas, inte hur
    boken lästes.
    """
    try:
        text = content.decode('utf-8-sig')
    except UnicodeDecodeError as error:
        raise GoodreadsError('Filen är inte en UTF-8-kodad CSV-fil.') from error
    reader = csv.DictReader(io.StringIO(text, newline=''))
    missing = [name for name in REQUIRED if name not in (reader.fieldnames or [])]
    if missing:
        raise GoodreadsError('Det här ser inte ut som Goodreads bibliotekscsv (Export Library). '
                             f'Saknar: {", ".join(missing)}.')
    books = [_book(line) for line in reader if (line['Title'] or '').strip()]
    if not books:
        raise GoodreadsError('Filen innehåller inga böcker.')
    return books


def _book(line: dict) -> dict:
    shelf = (line['Exclusive Shelf'] or '').strip()
    rating = _rating(line['My Rating'])
    date_read = _date(line.get('Date Read'))
    # Egna exklusiva hyllor är okända: betyg eller läsdatum avgör.
    status = GOODREADS_SHELF_STATUS.get(shelf) or ('read' if rating or date_read else 'to-read')
    shelves = (name.strip() for name in (line.get('Bookshelves') or '').split(','))
    isbns = [isbn for isbn in (_isbn(line['ISBN13']), _isbn(line.get('ISBN'))) if isbn]
    return {
        'title': line['Title'].strip(),
        'author': ' '.join((line['Author'] or '').split()),
        'year': _year(line.get('Original Publication Year') or line.get('Year Published')),
        'isbns': isbns,
        'isbn': isbns[0] if isbns else '',
        'rating': rating,
        'status': status,
        'date_read': date_read,
        'date_added': _date(line.get('Date Added')),
        'tags': [name for name in shelves if name and name not in GOODREADS_SHELF_STATUS],
        'source': 'goodreads',
    }


def _isbn(value: str | None) -> str:
    """'="9780000000001"' → '9780000000001'. Tomt fält skrivs som '=""'."""
    return (value or '').strip().lstrip('=').strip('"').replace('-', '').replace(' ', '')


def _rating(value: str | None) -> int | None:
    """'0' betyder inget betyg."""
    try:
        score = int(float(value or 0))
    except ValueError:
        return None
    return score if 1 <= score <= 5 else None


def _date(value: str | None) -> str | None:
    try:
        return datetime.strptime((value or '').strip(), '%Y/%m/%d').date().isoformat()
    except ValueError:
        return None


def _year(value: str | None) -> int | bool:
    text = (value or '').strip()
    return int(text) if text.lstrip('-').isdigit() else False
