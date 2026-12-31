"""Storytel-tolken och Libris-svaren (pytest, ingen Odoo). Endast syntetisk data."""
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib import libris, storytel  # noqa: E402

HEADER = ('Kund-ID,Titel,Bokens ISBN,Bokens längd,Bokens teckenmängd,Bokposition,Format,'
          'Startdatum,Senaste bokmärket skapades')
TODAY = date(2026, 6, 1)


def _csv(*rows):
    return ('﻿' + '\n'.join((HEADER,) + rows)).encode('utf-8')


def _row(title='Boken', isbn='9780000000001', position='100%', form='Ljudbok',
         bookmark='2026-01-02', account='1'):
    return f'{account},{title},{isbn},01:00:00,,{position},{form},2025-12-01T10:00:00Z,{bookmark}T10:00:00Z'


def _books(*rows, lookup=None):
    return storytel.books(storytel.parse(_csv(*rows))[1], lookup or {}, TODAY)


def test_parse_reads_account_and_rows():
    account, rows = storytel.parse(_csv(_row(position='38%', form='E-bok')))
    assert account == '1'
    assert rows[0]['progress'] == 38.0
    assert rows[0]['format'] == 'ebook'
    assert rows[0]['bookmark'] == date(2026, 1, 2)


@pytest.mark.parametrize('content', [b'a,b\n1,2', HEADER.encode('utf-8'), b'\xff\xfe\x00',
                                     _csv(_row(), _row(account='2'))])
def test_parse_rejects_other_files(content):
    with pytest.raises(storytel.StorytelError):
        storytel.parse(content)


@pytest.mark.parametrize('position,bookmark,status', [
    ('90%', '2020-01-01', 'read'), ('89%', '2026-05-01', 'reading'),
    ('89%', '2025-01-01', 'dnf'), ('9%', '2026-05-01', None),
])
def test_status_from_position(position, bookmark, status):
    book = _books(_row(position=position, bookmark=bookmark))[0]
    assert book['status'] == status
    assert (book['date_read'] is not None) == (status == 'read')


def test_editions_of_one_book_are_merged():
    lookup = {'9780000000001': {'author': 'Ek, Erik', 'year': 2001}}
    books = _books(_row(position='20%', form='E-bok'),
                   _row(isbn='9780000000002', position='99%'), lookup=lookup)
    assert len(books) == 1
    assert books[0]['author'] == 'Ek, Erik'
    assert books[0]['isbns'] == ['9780000000001', '9780000000002']
    assert (books[0]['status'], books[0]['format']) == ('read', 'audio')


def test_same_title_by_two_authors_stays_apart():
    lookup = {'9780000000001': {'author': 'Ek, Erik'}, '9780000000002': {'author': 'Berg, Bo'}}
    books = _books(_row(), _row(isbn='9780000000002'), _row(isbn='9780000000003'), lookup=lookup)
    assert sorted(b['author'] for b in books) == ['', 'Berg, Bo', 'Ek, Erik']


@pytest.mark.parametrize('creator,author', [
    ('Ek, Erika, 1950-', 'Ek, Erika'), ('Berg, Bodil, 1858-1940', 'Berg, Bodil'),
    ('Lind, Lena', 'Lind, Lena'), (['Ek, Erik, 1970-', 'Berg, Bo'], 'Ek, Erik'),
])
def test_libris_author_without_years(creator, author):
    record = {'title': 'T', 'creator': creator, 'date': '2026'}
    assert libris.parse({'xsearch': {'list': [record]}}) == {'title': 'T', 'author': author, 'year': 2026}


def test_libris_without_author_is_a_miss():
    assert libris.parse({'xsearch': {'list': [{'title': 'T'}]}}) is None
    assert libris.parse({'xsearch': {'list': []}}) is None


def test_libris_hits_keep_printed_swedish_books_once():
    book = {'title': 'T : roman', 'creator': 'Efternamn, Förnamn, 1900-1950', 'type': 'book',
            'language': 'swe', 'isbn': '9789100000001', 'date': '2001'}
    records = [book,
               dict(book, isbn=['91-0-000000-2', '9789100000018'], date='2010'),
               dict(book, title='E', type='E-book'),
               dict(book, title='Eng', language='eng'),
               dict(book, title='Utan', isbn=None)]
    assert libris.parse_hits({'xsearch': {'list': records}}) == [
        {'isbn': '9789100000018', 'title': 'T', 'author': 'Förnamn Efternamn', 'year': 2010}]
