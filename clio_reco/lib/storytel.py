"""Storytels läshistorik (CSV) → en post per bok. Ingen Odoo.

Exporten har en rad per utgåva (ljudbok och e-bok har olika ISBN) och saknar
författare och betyg. Författaren kommer därför utifrån (``lookup``), och
utgåvor av samma bok slås ihop först när den är känd.
"""
from __future__ import annotations

import csv
import io
from datetime import date

from .matching import author_keys, title_keys

READ_PERCENT = 90.0
SKIP_PERCENT = 10.0
ONGOING_DAYS = 60

COL_ACCOUNT = 'Kund-ID'
COL_TITLE = 'Titel'
COL_ISBN = 'Bokens ISBN'
COL_POSITION = 'Bokposition'
COL_FORMAT = 'Format'
COL_STARTED = 'Startdatum'
COL_BOOKMARK = 'Senaste bokmärket skapades'
REQUIRED = (COL_ACCOUNT, COL_TITLE, COL_ISBN, COL_POSITION, COL_FORMAT, COL_BOOKMARK)

FORMATS = {'ljudbok': 'audio', 'e-bok': 'ebook'}


class StorytelError(ValueError):
    """Filen går inte att tolka. Texten visas för användaren."""


def parse(content: bytes) -> tuple[str, list[dict]]:
    """CSV-innehåll → (kund-id, rader)."""
    try:
        text = content.decode('utf-8-sig')
    except UnicodeDecodeError as error:
        raise StorytelError('Filen är inte en UTF-8-kodad CSV-fil.') from error
    reader = csv.DictReader(io.StringIO(text, newline=''))
    missing = [name for name in REQUIRED if name not in (reader.fieldnames or [])]
    if missing:
        raise StorytelError(f'Det här ser inte ut som Storytels export. Saknar: {", ".join(missing)}.')
    rows, accounts = [], set()
    for line in reader:
        title = (line[COL_TITLE] or '').strip()
        if not title:
            continue
        accounts.add((line[COL_ACCOUNT] or '').strip())
        rows.append({
            'title': title,
            'isbn': (line[COL_ISBN] or '').replace('-', '').replace(' ', ''),
            'progress': _percent(line[COL_POSITION]),
            'format': FORMATS.get((line[COL_FORMAT] or '').strip().lower(), 'unknown'),
            'started': _date(line.get(COL_STARTED)),
            'bookmark': _date(line[COL_BOOKMARK]),
        })
    if not rows:
        raise StorytelError('Filen innehåller inga böcker.')
    if len(accounts) != 1 or '' in accounts:
        raise StorytelError('Filen ska gälla exakt ett Storytel-konto.')
    return accounts.pop(), rows


def books(rows: list[dict], lookup: dict[str, dict], today: date | None = None) -> list[dict]:
    """Slå ihop utgåvor till böcker och sätt status.

    ``lookup`` är {isbn: {'author', 'year'}}. En utgåva utan författare ärver den
    från en annan utgåva med samma titel, om titeln bara har en författare.
    Poster under ``SKIP_PERCENT`` får status None.
    """
    today = today or date.today()
    by_title: dict[str, list[dict]] = {}
    for row in rows:
        by_title.setdefault(title_keys(row['title'])[0] or row['title'], []).append(row)

    result = []
    for editions in by_title.values():
        groups: dict[frozenset, list[dict]] = {}
        unknown = []
        for row in editions:
            keys = author_keys(lookup.get(row['isbn'], {}).get('author') or '')
            if keys:
                groups.setdefault(keys, []).append(row)
            else:
                unknown.append(row)
        if len(groups) == 1:
            next(iter(groups.values())).extend(unknown)
        elif unknown:
            groups[frozenset()] = unknown
        result.extend(_book(group, lookup, today) for group in groups.values())
    return result


def _book(editions: list[dict], lookup: dict, today: date) -> dict:
    best = max(editions, key=lambda r: (r['progress'], r['bookmark'] or date.min))
    info = next((lookup[r['isbn']] for r in editions if lookup.get(r['isbn'], {}).get('author')), {})
    bookmark = max((r['bookmark'] for r in editions if r['bookmark']), default=None)
    started = min((r['started'] for r in editions if r['started']), default=None)
    status = _status(best['progress'], bookmark, today)
    return {
        'title': best['title'],
        'author': info.get('author') or '',
        'year': info.get('year') or False,
        'isbns': sorted({r['isbn'] for r in editions if r['isbn']}),
        'format': best['format'],
        'progress': best['progress'],
        'status': status,
        # Datum bara för lästa: ett pågående bokmärke flyttas och får inte ge nya läsningar.
        'date_read': (best['bookmark'] or bookmark) if status == 'read' else None,
        'date_added': started,
    }


def _status(progress: float, bookmark: date | None, today: date) -> str | None:
    if progress >= READ_PERCENT:
        return 'read'
    if progress < SKIP_PERCENT:
        return None
    if bookmark and (today - bookmark).days <= ONGOING_DAYS:
        return 'reading'
    return 'dnf'


def _percent(value: str | None) -> float:
    try:
        return max(0.0, min(100.0, float((value or '').strip().rstrip('%').replace(',', '.'))))
    except ValueError:
        return 0.0


def _date(value: str | None) -> date | None:
    try:
        return date.fromisoformat((value or '').strip()[:10])
    except ValueError:
        return None
