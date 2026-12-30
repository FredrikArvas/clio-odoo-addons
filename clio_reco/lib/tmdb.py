"""Engelsk titel, beskrivning, upphov och affisch för filmer och serier från TMDB. Ingen Odoo.

Bara titeln och typen (film eller serie) skickas, aldrig vem som har sett något.
TMDB kräver att källan anges och att uppgifterna hämtas om inom sex månader.
"""
from __future__ import annotations

import functools
import json
import urllib.parse
import urllib.request

from .matching import title_keys

API_URL = 'https://api.themoviedb.org/3'
IMAGE_URL = 'https://image.tmdb.org/t/p/w500'
THUMBNAIL_URL = 'https://image.tmdb.org/t/p/w185'
USER_AGENT = 'poster-lookup/1.0'
TIMEOUT = 15
MAX_IMAGE_BYTES = 3 * 1024 * 1024
# Flera verk med samma titel: välj bara om ett har klart flest röster.
DOMINANCE = 5

PATHS = {'film': 'movie', 'series': 'tv'}


def lookup(title: str, kind: str, api_key: str, tmdb_id: int | None = None) -> dict | None:
    """{'tmdb_id', 'title_en', 'overview', 'creators', 'genres', 'votes',
    'poster_path'} eller None när träffen är osäker.

    Med ``tmdb_id`` (satt för hand) hämtas just den posten. Nätverksfel släpps
    vidare så att anroparen kan försöka igen senare.
    """
    path = PATHS[kind]
    if not tmdb_id:
        found = _get(f'search/{path}', api_key, query=title, language='sv-SE')
        tmdb_id = pick(title, found.get('results') or [])
    if not tmdb_id:
        return None
    detail = _get(f'{path}/{int(tmdb_id)}', api_key, language='en-US',
                  append_to_response='translations,credits,keywords')
    return {
        'tmdb_id': int(tmdb_id),
        'title_en': detail.get('title') or detail.get('name') or '',
        'overview': overview(detail),
        'creators': creators(detail, kind),
        'genres': genres(detail, path, api_key),
        'votes': detail.get('vote_count') or 0,
        'is_blocked': is_blocked(detail),
        'poster_path': detail.get('poster_path') or '',
    }


# Hela nyckelordet måste stämma: "homoeroticism" ska inte räknas.
BLOCKED_KEYWORDS = frozenset({
    'eroticism', 'erotica', 'erotic movie', 'softcore', 'hardcore pornography', 'pornography',
    'pornographic video', 'porno', 'porn actor', 'porn actress', 'porn star', 'porn industry',
    'sexploitation'})


def is_blocked(detail: dict) -> bool:
    """Sant för vuxenmärkta titlar och sådana med erotik- eller porrnyckelord."""
    block = detail.get('keywords') or {}
    # Filmer har listan under 'keywords', serier under 'results'.
    words = block.get('keywords') or block.get('results') or []
    return bool(detail.get('adult')) or any(
        (w.get('name') or '').lower() in BLOCKED_KEYWORDS for w in words)


@functools.lru_cache(maxsize=4)
def genre_names(path: str, api_key: str) -> dict:
    """{genre-id: svenskt namn}. Listan ändras sällan och hämtas en gång per process."""
    found = _get(f'genre/{path}/list', api_key, language='sv')
    return {g['id']: g['name'] for g in found.get('genres') or [] if g.get('name')}


def genres(detail: dict, path: str, api_key: str) -> list[str]:
    """Svenska genrenamn, engelska där översättning saknas."""
    found = detail.get('genres') or []
    if not found:
        return []
    swedish = genre_names(path, api_key)
    return [name for g in found if (name := swedish.get(g.get('id')) or g.get('name'))]


def creators(detail: dict, kind: str) -> str:
    """Regissören för en film, skaparen för en serie. Flera skiljs med komma."""
    if kind == 'series':
        people = detail.get('created_by') or []
    else:
        crew = (detail.get('credits') or {}).get('crew') or []
        people = [p for p in crew if p.get('job') == 'Director']
    return ', '.join(dict.fromkeys(p['name'] for p in people if p.get('name')))


def overview(detail: dict) -> str:
    """Svensk beskrivning om TMDB har en, annars den engelska."""
    for item in (detail.get('translations') or {}).get('translations') or []:
        text = ((item.get('data') or {}).get('overview') or '').strip()
        if item.get('iso_639_1') == 'sv' and text:
            return text
    return (detail.get('overview') or '').strip()


def brief(row: dict) -> dict:
    """Det en träfflista behöver, ur ett sök-, rekommendations- eller detaljsvar."""
    date = row.get('release_date') or row.get('first_air_date') or ''
    genre_ids = row.get('genre_ids') or [g.get('id') for g in row.get('genres') or []]
    return {
        'tmdb_id': int(row['id']),
        'title': row.get('title') or row.get('name') or '',
        'year': int(date[:4]) if date[:4].isdigit() else 0,
        'poster_path': row.get('poster_path') or '',
        'votes': row.get('vote_count') or 0,
        'genre_ids': genre_ids,
    }


def _briefs(rows: list[dict]) -> list[dict]:
    return [brief(r) for r in rows if r.get('id') and not r.get('adult')]


def search(term: str, kind: str, api_key: str, limit: int = 6) -> list[dict]:
    """Träffar på en sökterm, i TMDB:s ordning. Bara söktermen skickas."""
    found = _get(f'search/{PATHS[kind]}', api_key, query=term, language='sv-SE')
    return _briefs(found.get('results') or [])[:limit]


def recommendations(tmdb_id: int, kind: str, api_key: str) -> list[dict]:
    """TMDB:s rekommendationer utifrån en titel."""
    found = _get(f'{PATHS[kind]}/{int(tmdb_id)}/recommendations', api_key, language='sv-SE')
    return _briefs(found.get('results') or [])


def summary(tmdb_id: int, kind: str, api_key: str) -> dict:
    """En enskild titel med svenskt namn."""
    return brief(_get(f'{PATHS[kind]}/{int(tmdb_id)}', api_key, language='sv-SE'))


def pick(title: str, results: list[dict]) -> int | None:
    """Id för den post vars svenska titel eller originaltitel är exakt ``title``."""
    wanted = title_keys(title)[0]
    names = ('title', 'name', 'original_title', 'original_name')
    exact = [r for r in results
             if any(title_keys(r.get(n) or '')[0] == wanted for n in names)]
    exact.sort(key=lambda r: r.get('vote_count') or 0, reverse=True)
    if not exact:
        return None
    if len(exact) > 1 and (exact[0].get('vote_count') or 0) < DOMINANCE * (exact[1].get('vote_count') or 0 or 1):
        return None
    return exact[0]['id']


def poster(poster_path: str, base_url: str = IMAGE_URL) -> bytes:
    """Affischen som bytes."""
    request = urllib.request.Request(base_url + poster_path, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        content = response.read(MAX_IMAGE_BYTES + 1)
    if len(content) > MAX_IMAGE_BYTES:
        raise ValueError('Affischen är för stor.')
    return content


def _get(path: str, api_key: str, **params) -> dict:
    # Nyckeln ligger i adressen: logga aldrig adressen.
    query = urllib.parse.urlencode(dict(params, api_key=api_key))
    request = urllib.request.Request(f'{API_URL}/{path}?{query}', headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return json.load(response)
