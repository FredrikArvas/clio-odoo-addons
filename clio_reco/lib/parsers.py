"""Parsers för bokkällor → normaliserade dict-rader. Ingen Odoo.

Format på utdata
----------------
work   {'title', 'author', 'isbn', 'year', 'lang', 'genres': [...], 'description',
        'series', 'series_number', 'source', 'source_key'}
entry  {'person', 'title', 'author', 'rating' (int|None), 'status', 'date_read',
        'date_added', 'source', 'external_id'}

Persondata (vem som läst vad) lämnar aldrig Dropbox/servern; parserna läser
bara de kolumner som behövs.
"""
from __future__ import annotations

import csv
import json
import re
from datetime import date, datetime
from pathlib import Path

from .matching import author_display, split_series

GOODREADS_RATING_TEXT = {
    'did not like it': 1,
    'it was ok': 2,
    'liked it': 3,
    'really liked it': 4,
    'it was amazing': 5,
}

# Thema-ämneskoder (två första tecknen) → svensk genre. Kvalificerare
# (siffror: geografi, språk, tid, ålder) ignoreras.
THEMA_GENRES = {
    'FA': 'Samtida skönlitteratur', 'FB': 'Skönlitteratur', 'FC': 'Klassiker',
    'FD': 'Skönlitteratur', 'FF': 'Deckare', 'FH': 'Thriller', 'FJ': 'Äventyr',
    'FK': 'Skräck', 'FL': 'Science fiction', 'FM': 'Fantasy', 'FN': 'Skönlitteratur',
    'FP': 'Erotik', 'FR': 'Romance', 'FT': 'Släktkrönika', 'FU': 'Humor',
    'FV': 'Historisk roman', 'FW': 'Religiös skönlitteratur', 'FX': 'Skönlitteratur',
    'FY': 'Skönlitteratur', 'FZ': 'Skönlitteratur',
    'YF': 'Ungdomsbok', 'YB': 'Barnbok', 'YD': 'Barnbok', 'YN': 'Barnbok (fakta)',
    'BG': 'Biografi', 'BM': 'Memoarer', 'BT': 'Biografi', 'DN': 'Biografi & sakprosa',
    'DC': 'Poesi', 'DS': 'Litteraturvetenskap',
    'JB': 'Samhälle', 'JP': 'Politik', 'JH': 'Samhälle', 'JK': 'Samhälle',
    'JM': 'Psykologi', 'JW': 'Krig & militär',
    'VS': 'Självhjälp', 'VF': 'Hälsa', 'VX': 'Andlighet', 'VFJ': 'Hälsa',
    'KJ': 'Ledarskap & företag', 'KF': 'Ekonomi', 'KC': 'Ekonomi',
    'QR': 'Religion', 'QD': 'Filosofi',
    'NH': 'Historia', 'PD': 'Vetenskap', 'RN': 'Natur & miljö', 'WN': 'Natur & miljö',
    'WH': 'Humor', 'WS': 'Sport', 'SF': 'Sport', 'WT': 'Resor', 'WM': 'Trädgård',
    'MM': 'Hälsa', 'MB': 'Hälsa', 'MQ': 'Hälsa', 'AV': 'Konst & musik',
    'AG': 'Konst & musik', 'UB': 'Teknik',
}

_AVG_RE = re.compile(r'^\d\.\d\d$')
_DATE_FORMATS = ('%b %d, %Y', '%b %Y', '%Y', '%Y-%m-%d')
_SV_MONTHS = {
    'januari': 1, 'februari': 2, 'mars': 3, 'april': 4, 'maj': 5, 'juni': 6,
    'juli': 7, 'augusti': 8, 'september': 9, 'oktober': 10, 'november': 11,
    'december': 12,
}


# ---------------------------------------------------------------- hjälpare

def parse_date(value) -> str | None:
    """Goodreads/Notion/ISO-datum → 'YYYY-MM-DD' eller None."""
    if value is None:
        return None
    if isinstance(value, (datetime, date)):
        return value.strftime('%Y-%m-%d')
    text = str(value).replace('\xa0', ' ').strip()
    if not text or text.lower() == 'not set':
        return None
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).strftime('%Y-%m-%d')
        except ValueError:
            continue
    m = re.match(r'^(\d{1,2}) (\w+) (\d{4})', text)
    if m and m.group(2).lower() in _SV_MONTHS:
        return date(int(m.group(3)), _SV_MONTHS[m.group(2).lower()], int(m.group(1))).isoformat()
    return None


def thema_genres(codes: str | None) -> list[str]:
    genres = []
    for code in (codes or '').split(','):
        code = code.strip().upper()
        genre = THEMA_GENRES.get(code[:3]) or THEMA_GENRES.get(code[:2])
        if genre and genre not in genres:
            genres.append(genre)
    return genres


def _year(value) -> int | None:
    m = re.search(r'\d{4}', str(value or ''))
    return int(m.group()) if m else None


def _clean(value) -> str:
    return str(value or '').replace('\xa0', ' ').strip()


# ---------------------------------------------------------------- Goodreads

def parse_goodreads_rows(rows, person: str) -> list[dict]:
    """Rader från Goodreads 'My Books'-kopia (xlsx-celler) → entries.

    Kolumnordningen varierar mellan exporterna; ankaret är cellen med
    Goodreads snittbetyg ('4.15'): titel och författare står före,
    eget betyg, läsdatum och tilläggsdatum efter.
    """
    entries = []
    for row in rows:
        cells = list(row)
        anchor = next((i for i, c in enumerate(cells)
                       if isinstance(c, str) and _AVG_RE.match(c.strip())), None)
        if anchor is None or anchor < 2:
            continue
        title = _clean(cells[anchor - 2])
        if not title:
            continue
        rating_text = _clean(cells[anchor + 1] if anchor + 1 < len(cells) else '').lower()
        rating = GOODREADS_RATING_TEXT.get(rating_text)
        date_read = parse_date(cells[anchor + 3] if anchor + 3 < len(cells) else None)
        date_added = parse_date(cells[anchor + 4] if anchor + 4 < len(cells) else None)
        entries.append({
            'person': person,
            'title': title,
            'author': author_display(_clean(cells[anchor - 1])),
            'rating': rating,
            # Kopian saknar hylla: betyg eller läsdatum ⇒ läst, annars "vill läsa".
            'status': 'read' if (rating or date_read) else 'to-read',
            'date_read': date_read,
            'date_added': date_added,
            'source': 'goodreads',
            'external_id': None,
        })
    return entries


def read_goodreads_xlsx(path: Path, person: str) -> list[dict]:
    import openpyxl  # lokalt beroende, bara vid filinläsning
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        rows = workbook.worksheets[0].iter_rows(values_only=True)
        return parse_goodreads_rows(rows, person)
    finally:
        workbook.close()


def _goodreads_rating(value) -> int | None:
    text = _clean(value)
    return int(text) if text in ('1', '2', '3', '4', '5') else None


# Goodreads exklusiva hyllor → läsningens status.
GOODREADS_SHELF_STATUS = {
    'read': 'read',
    'to-read': 'to-read',
    'currently-reading': 'reading',
    'did-not-finish': 'dnf',
    'dnf': 'dnf',
}


def _goodreads_tags(row) -> list[str]:
    """Egna taggar ur ``hyllor``: allt utom de hyllor som redan blir status."""
    names = (name.strip() for name in (row.get('hyllor') or '').split(','))
    return [name for name in names if name and name not in GOODREADS_SHELF_STATUS]


def parse_goodreads_csv_rows(rows, person: str, read_ids: set[str] | None = None
                             ) -> tuple[list[dict], list[dict]]:
    """Rader från goodreads_fetch.py (clio-library) → (works, entries).

    Kolumnen ``status`` (Goodreads exklusiva hylla) styr när den finns och är
    känd, och ``hyllor`` ger taggarna. Äldre filer saknar båda: med
    ``read_ids`` (book_id från profilens read-fil) blir de raderna lästa;
    övriga räknas som lästa vid betyg eller läsdatum och annars som "vill
    läsa". Utan ``read_ids`` är filen själv en read-fil och alla rader är lästa.
    """
    works, entries = [], []
    for row in rows:
        title = _clean(row.get('titel'))
        if not title:
            continue
        book_id = _clean(row.get('book_id')) or None
        author = author_display(_clean(row.get('forfattare')))
        rating = _goodreads_rating(row.get('betyg'))
        date_read = parse_date(row.get('datum_last'))
        shelf_status = GOODREADS_SHELF_STATUS.get(_clean(row.get('status')))
        if shelf_status:
            status = shelf_status
        elif read_ids is None or (book_id and book_id in read_ids):
            status = 'read'
        else:
            status = 'read' if (rating or date_read) else 'to-read'
        works.append({
            'title': title, 'author': author,
            'isbn': _clean(row.get('isbn13')) or _clean(row.get('isbn')) or None,
            'year': _year(row.get('utgivningsar')), 'genres': [],
            'source': 'goodreads', 'source_key': book_id,
        })
        entries.append({
            'person': person, 'title': title, 'author': author, 'rating': rating,
            'status': status, 'date_read': date_read,
            'date_added': parse_date(row.get('datum_tillagd')),
            'source': 'goodreads', 'external_id': book_id,
            'tags': _goodreads_tags(row),
        })
    return works, entries


def _read_fetch_csv(path: Path) -> list[dict]:
    with path.open(encoding='utf-8-sig', newline='') as handle:
        return list(csv.DictReader(handle, delimiter=';'))


def read_goodreads_csv(directory: Path, key: str, person: str) -> tuple[list[dict], list[dict]]:
    """goodreads_<key>_all.csv och/eller goodreads_<key>_read.csv → (works, entries).

    Finns all-filen används den (hela hyllan), med read-filen som facit för
    vad som är läst. Annars används read-filen ensam.
    """
    all_path = directory / f'goodreads_{key}_all.csv'
    read_path = directory / f'goodreads_{key}_read.csv'
    read_rows = _read_fetch_csv(read_path) if read_path.exists() else None
    if all_path.exists():
        # Ingen read-fil ⇒ tom mängd, och betyg/läsdatum avgör.
        read_ids = {_clean(r.get('book_id')) for r in read_rows or []}
        return parse_goodreads_csv_rows(_read_fetch_csv(all_path), person, read_ids)
    if read_rows is not None:
        return parse_goodreads_csv_rows(read_rows, person)
    raise FileNotFoundError(f'Ingen Goodreads-CSV för nyckeln {key!r} i {directory}')


# ---------------------------------------------------------------- Notion

def parse_notion_books(data: dict) -> list[dict]:
    """arvas_books_v3.json → works (läsningarna saknar säker bok-nyckel)."""
    works = []
    for book in data.get('books', []):
        title = _clean(book.get('title'))
        if not title:
            continue
        base, series, number = split_series(title)
        works.append({
            'title': base,
            'author': author_display(_clean(book.get('author'))),
            'isbn': _clean(book.get('isbn')) or None,
            'year': _year(book.get('year')),
            'lang': _clean(book.get('lang')) or None,
            'genres': thema_genres(book.get('thema')),
            'description': _clean(book.get('primary_theme')) or None,
            'series': series,
            'series_number': number,
            'source': 'notion',
            'source_key': None,
        })
    return works


def read_notion_json(path: Path) -> list[dict]:
    return parse_notion_books(json.loads(Path(path).read_text(encoding='utf-8')))


def parse_bokregister_rows(rows, rating_columns: dict | None = None) -> tuple[list[dict], list[dict]]:
    """Notion Bokregister-export (CSV-dictar) → (works, entries).

    `rating_columns` = {kolumnnamn: personetikett}, t.ex. {'Annas betyg': 'Anna'}
    (ligger i personkonfigurationen utanför repo). Entries bara för ifyllda
    stjärnbetyg ('⭐⭐⭐⭐').
    """
    rating_columns = rating_columns or {}
    works, entries = [], []
    for row in rows:
        title = _clean(row.get('Titel'))
        if not title:
            continue
        author = author_display(_clean(row.get('Författare')))
        if author.lower() in {'okänd', 'antologi'}:
            author = ''
        base, series, number = split_series(title)
        works.append({
            'title': base, 'author': author,
            'isbn': _clean(row.get('ISBN')) or None,
            'year': _year(row.get('År')),
            'lang': _clean(row.get('Språk')) or None,
            'genres': [],
            'description': _clean(row.get('Primärt tema')) or None,
            'series': series, 'series_number': number,
            'source': 'notion', 'source_key': None,
        })
        for column, person in rating_columns.items():
            stars = _clean(row.get(column)).count('⭐')
            if stars:
                entries.append({
                    'person': person, 'title': base, 'author': author,
                    'rating': min(stars, 5), 'status': 'read',
                    'date_read': None, 'date_added': None,
                    'source': 'notion', 'external_id': None,
                })
    return works, entries


def read_bokregister_csv(path: Path, rating_columns: dict | None = None) -> tuple[list[dict], list[dict]]:
    with open(path, encoding='utf-8-sig', newline='') as handle:
        return parse_bokregister_rows(csv.DictReader(handle), rating_columns)
