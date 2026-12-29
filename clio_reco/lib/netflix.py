"""Netflix visningshistorik per profil (CSV: Title, Date) → en post per film eller serie. Ingen Odoo.

Filen gäller en profil och har en rad per titel med senaste datum. Den anger
varken tittartid, upphovsperson eller typ: allt i listan räknas som påbörjat,
filmer som sedda, och serier känns igen på titelns uppbyggnad.
"""
from __future__ import annotations

import csv
import io
import re
from collections import Counter
from datetime import date, datetime

SERIES_EPISODES = 3
ONGOING_DAYS = 60

HISTORY_COLUMNS = ('Title', 'Date')
RATING_COLUMNS = ('Profile Name', 'Title Name', 'Rating Type', 'Star Value', 'Thumbs Value', 'Event Utc Ts')
THUMBS = {'1': 2, '2': 4, '3': 5}  # 0 = borttaget betyg
DATE_FORMATS = ('%m/%d/%y', '%Y-%m-%d')

# Säsongsled mellan serienamn och avsnitt, och avsnittsled utan egen titel.
_SEASON_RE = re.compile(
    r'^(Säsong|Season|Series|Volym|Vol\.|Del|Part|Samling|Collection|Bok|Book|Kapitel|Chapter|'
    r'Miniserie|Limited Series)(?!\w)', re.IGNORECASE)
_EPISODE_RE = re.compile(r'^(Pilotavsnitt|(Avsnitt|Episode|Kapitel|Chapter) \w+)$', re.IGNORECASE)


class NetflixError(ValueError):
    """Filen går inte att tolka. Texten visas för användaren."""


def parse_history(content: bytes) -> list[tuple[str, date | None]]:
    """CSV-innehåll → [(titel, datum)]."""
    rows = []
    for line in _reader(content, HISTORY_COLUMNS, 'visningshistorik'):
        title = (line['Title'] or '').strip()
        # Titlar som börjar med ':' saknar namn i exporten.
        if title and not title.startswith(':'):
            rows.append((title, _date(line['Date'])))
    if not rows:
        raise NetflixError('Filen innehåller ingen visningshistorik.')
    return rows


def titles(rows: list[tuple[str, date | None]], today: date | None = None) -> list[dict]:
    """Filmer och serier med status och datum."""
    today = today or date.today()
    shows = _shows({title for title, _ in rows})
    grouped: dict[tuple[str, str], list] = {}
    for title, day in rows:
        show = shows.get(title)
        grouped.setdefault((show, 'series') if show else (title, 'film'), []).append((title, day))
    return [_entry(name, kind, views, today) for (name, kind), views in grouped.items()]


def _shows(all_titles: set[str]) -> dict[str, str]:
    """{avsnittstitel: serienamn}. Titlar som saknas här är filmer.

    Säsong 1 skrivs ofta ``Serie: Avsnitt``. Därför räknas också ett namn som
    flera titlar börjar med, eller som syns med säsong på en annan rad.
    """
    marked = {title: show for title in all_titles if (show := _marked_show(title))}
    known = set(marked.values())
    first = Counter(title.split(': ')[0] for title in all_titles if ': ' in title)
    known |= {name for name, count in first.items()
              if count > 1 and not any(show.startswith(name + ': ') for show in known)}
    result = dict(marked)
    for title in all_titles - set(marked):
        matches = [show for show in known if title.startswith(show + ': ')]
        if matches:
            result[title] = max(matches, key=len)
    return result


def _marked_show(title: str) -> str | None:
    """Serienamnet när titeln själv visar att den är ett avsnitt."""
    parts = title.split(': ')
    for index in range(1, len(parts) - 1):
        if _SEASON_RE.match(parts[index]):
            return ': '.join(parts[:index])
    if len(parts) > 1 and _EPISODE_RE.match(parts[-1]):
        return ': '.join(parts[:-1])
    return None


def _entry(name: str, kind: str, views: list, today: date) -> dict:
    dates = [day for _, day in views if day]
    episodes = len(views) if kind == 'series' else 0
    status = 'read'
    if kind == 'series' and episodes < SERIES_EPISODES:
        recent = dates and (today - max(dates)).days <= ONGOING_DAYS
        status = 'reading' if recent else 'dnf'
    return {
        'title': name, 'kind': kind, 'status': status, 'episode_count': episodes,
        # Läsdatum bara för sedda: ett pågående datum flyttas och får inte ge nya läsningar.
        'date_read': max(dates, default=None) if status == 'read' else None,
        'date_added': min(dates, default=None),
    }


def parse_ratings(content: bytes, profile: str) -> dict[str, dict]:
    """Ratings.csv → {titel: {'rating', 'date'}} för profilen. Senaste betyget gäller."""
    latest: dict[str, tuple[str, int]] = {}
    seen_profiles = set()
    for line in _reader(content, RATING_COLUMNS, 'Ratings.csv'):
        title = (line['Title Name'] or '').strip()
        name = (line['Profile Name'] or '').strip()
        seen_profiles.add(name)
        if not title or name != profile:
            continue
        stamp = (line['Event Utc Ts'] or '').strip()
        if title not in latest or stamp >= latest[title][0]:
            latest[title] = (stamp, _score(line))
    if seen_profiles and profile not in seen_profiles:
        raise NetflixError(f'Profilen finns inte i betygsfilen. Välj en av: {", ".join(sorted(seen_profiles))}.')
    return {title: {'rating': score, 'date': _date(stamp[:10])}
            for title, (stamp, score) in latest.items() if score}


def _score(line: dict) -> int:
    if (line['Rating Type'] or '').strip().lower() == 'star':
        value = (line['Star Value'] or '').strip()
        return int(value) if value in ('1', '2', '3', '4', '5') else 0
    return THUMBS.get((line['Thumbs Value'] or '').strip(), 0)


def _reader(content: bytes, required: tuple, name: str) -> csv.DictReader:
    try:
        text = content.decode('utf-8-sig')
    except UnicodeDecodeError as error:
        raise NetflixError(f'{name} är inte en UTF-8-kodad CSV-fil.') from error
    reader = csv.DictReader(io.StringIO(text, newline=''))
    missing = [column for column in required if column not in (reader.fieldnames or [])]
    if missing:
        raise NetflixError(f'Det här ser inte ut som Netflix {name}. Saknar: {", ".join(missing)}.')
    return reader


def _date(value: str | None) -> date | None:
    for pattern in DATE_FORMATS:
        try:
            return datetime.strptime((value or '').strip(), pattern).date()
        except ValueError:
            continue
    return None
