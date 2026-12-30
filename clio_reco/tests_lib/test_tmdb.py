"""TMDB-urvalet (pytest, ingen Odoo, inget nät). Endast påhittade titlar."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib import tmdb  # noqa: E402


def _hit(number, title, votes=10, original=None):
    return {'id': number, 'title': title, 'original_title': original or title, 'vote_count': votes}


def test_exact_title_only():
    hits = [_hit(1, 'Skogen: Del två', 900), _hit(2, 'Skogen', 5)]
    assert tmdb.pick('Skogen', hits) == 2
    assert tmdb.pick('Sjön', hits) is None


def test_original_title_counts():
    assert tmdb.pick('The Forest', [_hit(1, 'Skogen', original='The Forest')]) == 1


def test_same_title_needs_a_clear_winner():
    assert tmdb.pick('Skogen', [_hit(1, 'Skogen', 100), _hit(2, 'Skogen', 90)]) is None
    assert tmdb.pick('Skogen', [_hit(1, 'Skogen', 3), _hit(2, 'Skogen', 900)]) == 2
    assert tmdb.pick('Skogen', [_hit(1, 'Skogen', 0), _hit(2, 'Skogen', 0)]) is None


def test_lookup_uses_given_id_and_reads_english_title(monkeypatch):
    calls = []

    def fake(path, api_key, **params):
        calls.append(path)
        return {'name': 'The Forest', 'poster_path': '/x.jpg'}

    monkeypatch.setattr(tmdb, '_get', fake)
    assert tmdb.lookup('Skogen', 'series', 'nyckel', tmdb_id=7) == {
        'tmdb_id': 7, 'title_en': 'The Forest', 'overview': '', 'creators': '', 'genres': [], 'votes': 0, 'is_blocked': False, 'poster_path': '/x.jpg'}
    assert calls == ['tv/7']


def test_overview_prefers_swedish_and_falls_back_to_english():
    swedish = {'iso_639_1': 'sv', 'data': {'overview': 'En skog.'}}
    detail = {'overview': 'A forest.', 'translations': {'translations': [swedish]}}
    assert tmdb.overview(detail) == 'En skog.'
    swedish['data']['overview'] = ''
    assert tmdb.overview(detail) == 'A forest.'
    assert tmdb.overview({}) == ''


def test_creators_are_director_or_series_creator():
    crew = [{'job': 'Director', 'name': 'Vera Skog'}, {'job': 'Editor', 'name': 'Bo Sjö'}]
    assert tmdb.creators({'credits': {'crew': crew}}, 'film') == 'Vera Skog'
    created = [{'name': 'Bo Sjö'}, {'name': 'Vera Skog'}]
    assert tmdb.creators({'created_by': created}, 'series') == 'Bo Sjö, Vera Skog'
    assert tmdb.creators({}, 'film') == ''


def test_genres_are_swedish_with_english_fallback(monkeypatch):
    monkeypatch.setattr(tmdb, '_get', lambda path, key, **params: {'genres': [{'id': 1, 'name': 'Skräck'}]})
    tmdb.genre_names.cache_clear()
    detail = {'genres': [{'id': 1, 'name': 'Horror'}, {'id': 2, 'name': 'Reality'}]}
    assert tmdb.genres(detail, 'movie', 'nyckel') == ['Skräck', 'Reality']
    tmdb.genre_names.cache_clear()


def test_blocked_needs_the_whole_keyword():
    assert tmdb.is_blocked({'keywords': {'keywords': [{'name': 'eroticism'}]}})
    assert tmdb.is_blocked({'keywords': {'results': [{'name': 'Porn Star'}]}})
    assert tmdb.is_blocked({'adult': True})
    assert not tmdb.is_blocked({'keywords': {'keywords': [{'name': 'homoeroticism'}]}})
