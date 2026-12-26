"""Matchning, parsers och motivering (pytest, ingen Odoo). Endast syntetisk data."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib import matching, motivation, parsers  # noqa: E402


def _index(*rows):
    return [matching.make_key(i, title, author) for i, (title, author) in enumerate(rows, 1)]


# ---------------------------------------------------------------- matchning

def test_series_suffix_is_stripped():
    assert matching.split_series('Bokens namn\xa0(Serien, #3)') == ('Bokens namn', 'Serien', '3')
    assert matching.split_series('Utan serie') == ('Utan serie', None, None)


def test_author_last_first_is_flipped():
    assert matching.author_display('Maas, Sarah J.\xa0*') == 'Sarah J. Maas'
    assert matching.author_keys('Anna Andersson & Bo Berg') == frozenset({'andersson', 'berg'})
    assert matching.author_keys('Okänd') == frozenset()


def test_exact_match_with_series_and_reversed_author():
    index = _index(('Bokens namn', 'Sarah J. Maas'))
    result = matching.match('Bokens namn (Serien, #1)', 'Maas, Sarah J.', index)
    assert (result.decision, result.work_id) == ('match', 1)


def test_subtitle_on_one_side_matches():
    index = _index(('Kärlek och respekt', 'Erik Ek'))
    result = matching.match('Kärlek och respekt: en undertitel', 'Ek, Erik', index)
    assert result.decision == 'match'


def test_two_different_subtitles_are_not_auto_matched():
    index = _index(('Serienamn: Första delen', 'Erik Ek'))
    result = matching.match('Serienamn: Andra delen', 'Erik Ek', index)
    assert result.decision != 'match' or result.ratio < 1


def test_same_title_other_author_goes_to_queue():
    index = _index(('Systrarna', 'Anna Andersson'))
    result = matching.match('Systrarna', 'Bo Berg', index)
    assert result.decision == 'queue'
    assert result.reason == 'författare skiljer'


def test_different_part_numbers_are_different_works():
    index = _index(('Min serie 1', 'Erik Ek'))
    result = matching.match('Min serie 4 (Min serie, #4)', 'Ek, Erik', index)
    assert result.decision == 'new'
    assert matching.match('Min serie 1 (Min serie, #1)', 'Ek, Erik', index).decision == 'match'


def test_small_spelling_difference_still_queued():
    index = _index(('Allt jag fått lära mig', 'Anna Andersson'))
    result = matching.match('Allt jag har fått lära mig', 'Anna Andersson', index)
    assert result.decision == 'queue'


def test_unrelated_title_is_new():
    index = _index(('Helt annan bok', 'Anna Andersson'))
    assert matching.match('Xylofonens hemlighet', 'Bo Berg', index).decision == 'new'


def test_swedish_letters_are_kept():
    full, _main = matching.title_keys('Å ö ä — Résumé')
    assert full == 'å ö ä resume'


# ---------------------------------------------------------------- parsers

def test_goodreads_rows_with_shifted_columns():
    rows = [
        ('cover', 'title', 'author', 'avg rating', 'rating', 'my rating', 'date read', 'date added'),
        (None, '#VALUE!', 'Bok A', 'Ek, Erik', '4.10', 'it was amazing', 'stars', 'not set', 'Jul 21, 2020', 'view'),
        (None, None, None, None, None, None, 'add to shelves', None, None, None),
        (None, None, '#VALUE!', 'Bok B (Serie, #2)', 'Berg, Bo *', '3.90', None, 'stars', 'Mar 3, 2021', 'Mar 1, 2021'),
        (None, '#VALUE!', 'Bok C', 'Ek, Erik', '3.50', None, 'stars', 'not set', 'Jan 2, 2022', 'view'),
    ]
    entries = parsers.parse_goodreads_rows(rows, 'Testperson')
    assert [e['title'] for e in entries] == ['Bok A', 'Bok B (Serie, #2)', 'Bok C']
    assert entries[0]['rating'] == 5 and entries[0]['status'] == 'read'
    assert entries[0]['date_added'] == '2020-07-21' and entries[0]['date_read'] is None
    assert entries[1]['rating'] is None and entries[1]['status'] == 'read'  # läsdatum finns
    assert entries[1]['author'] == 'Bo Berg'
    assert entries[2]['status'] == 'to-read'


_CSV_HEAD = ('profil;goodreads_user_id;book_id;titel;forfattare;isbn;isbn13;betyg;snittbetyg;'
             'sidor;utgivningsar;datum_last;datum_tillagd;hyllor;recension;url')


def _write_csv(path, *rows):
    path.write_text('\n'.join((_CSV_HEAD,) + rows) + '\n', encoding='utf-8')


def test_goodreads_csv_all_file_uses_read_file_as_shelf(tmp_path):
    _write_csv(tmp_path / 'goodreads_bo_all.csv',
               'bo;1;11;Läst bok;Ek, Erik;;9789100000001;4;4.1;300;2001;Mar 03, 2024;Feb 01, 2024;;;',
               'bo;1;12;Önskebok;Berg, Bo;9100000002;;;3.9;200;2010;;Jan 02, 2025;;;',
               'bo;1;13;Odaterad läst;Ek, Erik;;;;3.5;;;;Jan 05, 2025;;;')
    _write_csv(tmp_path / 'goodreads_bo_read.csv',
               'bo;1;11;Läst bok;Ek, Erik;;9789100000001;4;4.1;300;2001;Mar 03, 2024;Feb 01, 2024;;;',
               'bo;1;13;Odaterad läst;Ek, Erik;;;;3.5;;;;Jan 05, 2025;;;')
    works, entries = parsers.read_goodreads_csv(tmp_path, 'bo', 'Bo')
    by_title = {e['title']: e for e in entries}
    assert by_title['Läst bok']['status'] == 'read' and by_title['Läst bok']['rating'] == 4
    assert by_title['Läst bok']['date_read'] == '2024-03-03'
    assert by_title['Önskebok']['status'] == 'to-read' and by_title['Önskebok']['rating'] is None
    assert by_title['Odaterad läst']['status'] == 'read'
    assert by_title['Läst bok']['author'] == 'Erik Ek' and by_title['Läst bok']['external_id'] == '11'
    isbns = {w['title']: w['isbn'] for w in works}
    assert isbns == {'Läst bok': '9789100000001', 'Önskebok': '9100000002', 'Odaterad läst': None}


def test_goodreads_csv_read_file_alone_means_all_read(tmp_path):
    _write_csv(tmp_path / 'goodreads_cid_read.csv',
               'cid;2;21;Bok utan betyg;Ek, Erik;;;;3.0;;;;;;;')
    _works, entries = parsers.read_goodreads_csv(tmp_path, 'cid', 'Cid')
    assert [(e['title'], e['status'], e['rating']) for e in entries] == [('Bok utan betyg', 'read', None)]


def test_goodreads_csv_status_and_tags(tmp_path):
    head = 'book_id;titel;forfattare;betyg;datum_last;status;hyllor'
    rows = ('1;Pågående;Ek, Erik;;;currently-reading;currently-reading, bokkalender-2026',
            '2;Avbruten;Ek, Erik;3;;did-not-finish;did-not-finish',
            '3;Okänd hylla;Ek, Erik;;;pausad;pausad')
    (tmp_path / 'goodreads_dan_all.csv').write_text('\n'.join((head,) + rows) + '\n', encoding='utf-8')
    _works, entries = parsers.read_goodreads_csv(tmp_path, 'dan', 'Dan')
    assert [(e['status'], e['tags']) for e in entries] == [
        ('reading', ['bokkalender-2026']), ('dnf', []), ('to-read', ['pausad'])]


def test_goodreads_csv_missing_files_raise(tmp_path):
    import pytest
    with pytest.raises(FileNotFoundError):
        parsers.read_goodreads_csv(tmp_path, 'saknas', 'Saknas')


def test_parse_date_formats():
    assert parsers.parse_date('Jul 21, 2020') == '2020-07-21'
    assert parsers.parse_date('17 mars 2026') == '2026-03-17'
    assert parsers.parse_date('not set') is None
    assert parsers.parse_date('2024-01-05') == '2024-01-05'


def test_thema_genres():
    assert parsers.thema_genres('FM, FRD, 1KBB') == ['Fantasy', 'Romance']
    assert parsers.thema_genres(None) == []


def test_bokregister_rows_and_star_ratings():
    rows = [
        {'Titel': 'Bok A', 'Författare': 'Okänd', 'ISBN': '', 'År': '2020', 'Språk': 'sv',
         'Primärt tema': 'Tema', 'Annas betyg': '⭐⭐⭐⭐', 'Bos betyg': ''},
        {'Titel': '', 'Författare': 'X'},
    ]
    works, entries = parsers.parse_bokregister_rows(rows, {'Annas betyg': 'Anna', 'Bos betyg': 'Bo'})
    assert len(works) == 1 and works[0]['author'] == '' and works[0]['year'] == 2020
    assert parsers.parse_bokregister_rows(rows)[1] == []
    assert entries == [{
        'person': 'Anna', 'title': 'Bok A', 'author': '', 'rating': 4, 'status': 'read',
        'date_read': None, 'date_added': None, 'source': 'notion', 'external_id': None,
    }]


# ---------------------------------------------------------------- motivering

REC = {'work_id': 7, 'title': 'Bok A', 'author': 'Erik Ek', 'genres': ['Deckare'],
       'liker_count': 2, 'twin_avg': 4.5, 'mean_overlap': 12.0, 'confidence': 'medium',
       'read_in_group': 0, 'wished_in_group': 1, 'is_relaxed': False,
       'twin_names': ['Hemlig Person']}


def test_llm_items_contain_no_names():
    prompt = motivation.build_user_prompt([REC], 3)
    assert 'Hemlig Person' not in prompt
    assert 'Bok A' in prompt and 'Deckare' in prompt


def test_parse_llm_response_filters_ids():
    text = 'Här: {"motiveringar": [{"id": 7, "text": "Bra"}, {"id": 99, "text": "Fel"}]}'
    assert motivation.parse_llm_response(text, {7}) == {7: 'Bra'}
    assert motivation.parse_llm_response('inte json', {7}) == {}


def test_template_text():
    text = motivation.template_text(REC)
    assert text.startswith('2 smaktvillingar gav i snitt 4,5 av 5')
    assert 'vill-läsa' in text
