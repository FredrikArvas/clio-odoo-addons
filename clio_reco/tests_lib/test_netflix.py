"""Netflix-tolken (pytest, ingen Odoo). Endast påhittad data."""
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib import netflix  # noqa: E402

TODAY = date(2026, 6, 1)
RATING_HEADER = 'Profile Name,Title Name,Rating Type,Star Value,Thumbs Value,Event Utc Ts'


def _csv(header, rows):
    return ('﻿' + '\n'.join((header, *rows))).encode('utf-8')


def _titles(*rows):
    content = _csv('Title,Date', [f'"{title}","{day}"' for title, day in rows])
    return {item['title']: item for item in netflix.titles(netflix.parse_history(content), TODAY)}


@pytest.mark.parametrize('title, show', [
    ('Skogen: Säsong 2: Regnet', 'Skogen'),
    ('Jakten: Natten i byn: Miniserie: Spåren', 'Jakten: Natten i byn'),
    ('Kastanjen: Avsnitt 3', 'Kastanjen'),
    ('Kontoret: Pilotavsnitt', 'Kontoret'),
    ('Ön: Del två av resan', None),
    ('Hjälten: I nationens intresse', None),
    ('Ensam film', None),
])
def test_series_is_recognised_from_the_title(title, show):
    found = _titles((title, '1/2/25'))
    assert list(found) == [show or title]
    assert found[show or title]['kind'] == ('series' if show else 'film')


def test_first_season_without_marker_joins_the_series():
    found = _titles(('Sjukhuset: Säsong 2: Natt', '3/1/25'), ('Sjukhuset: Jour', '1/2/25'),
                    ('Sjukhuset: Larm: Del 2', '1/3/25'),
                    ('Borgen och riket: Havet', '1/2/25'), ('Borgen och riket: Land: Norr', '1/2/25'))
    assert {t: v['episode_count'] for t, v in found.items()} == {'Sjukhuset': 3, 'Borgen och riket': 2}
    series = found['Sjukhuset']
    assert (series['status'], series['date_read'], series['date_added']) == (
        'read', date(2025, 3, 1), date(2025, 1, 2))


def test_status():
    found = _titles(('Filmen', '10/28/22'), ('Gammal: Avsnitt 1', '1/2/25'),
                    ('Ny: Avsnitt 1', '5/20/26'))
    assert [found[t]['status'] for t in ('Filmen', 'Gammal', 'Ny')] == ['read', 'dnf', 'reading']
    assert found['Filmen']['date_read'] == date(2022, 10, 28)
    assert found['Gammal']['date_read'] is None


def test_nameless_titles_are_left_out():
    assert list(_titles((' : Avsnitt 1', '1/2/25'), ('Filmen', '1/2/25'))) == ['Filmen']


def test_ratings_latest_wins_and_removed_rating_is_dropped():
    content = _csv(RATING_HEADER, [
        'Vera,Upp,thumb,,2,2024-01-01 10:00:00',
        'Vera,Ner,thumb,,1,2024-01-01 10:00:00',
        'Vera,Älskad,thumb,,3,2024-01-01 10:00:00',
        'Vera,Ångrad,thumb,,2,2024-01-01 10:00:00',
        'Vera,Ångrad,thumb,,0,2024-02-01 10:00:00',
        'Vera,Stjärnor,star,3,,2017-01-01 10:00:00',
        'Ola,Annans,thumb,,3,2024-01-01 10:00:00',
    ])
    found = netflix.parse_ratings(content, 'Vera')
    assert {t: v['rating'] for t, v in found.items()} == {
        'Upp': 4, 'Ner': 2, 'Älskad': 5, 'Stjärnor': 3}
    assert found['Upp']['date'] == date(2024, 1, 1)
    with pytest.raises(netflix.NetflixError):
        netflix.parse_ratings(content, 'Saknas')


def test_wrong_file_is_rejected():
    with pytest.raises(netflix.NetflixError):
        netflix.parse_history(b'a,b\n1,2')
    with pytest.raises(netflix.NetflixError):
        netflix.parse_history(b'\xff\xfe\x00')
