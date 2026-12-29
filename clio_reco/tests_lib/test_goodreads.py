"""Goodreads-tolken (pytest, ingen Odoo). Endast syntetisk data."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib import goodreads  # noqa: E402

HEADER = ('Book Id,Title,Author,ISBN,ISBN13,My Rating,Year Published,Original Publication Year,'
          'Date Read,Date Added,Bookshelves,Exclusive Shelf')


def _row(title='Boken', author='Erik  Ek', isbn='="9100000001"', isbn13='="9789100000001"',
         rating='0', year='2014', original='1990', read='', added='2020/07/12',
         shelves='', shelf='to-read'):
    return (f'1,{title},{author},"{isbn.replace(chr(34), chr(34) * 2)}",'
            f'"{isbn13.replace(chr(34), chr(34) * 2)}",{rating},{year},{original},'
            f'{read},{added},"{shelves}",{shelf}')


def _parse(*rows):
    return goodreads.parse(('﻿' + '\n'.join((HEADER,) + rows)).encode('utf-8'))


def test_parse_reads_fields():
    book = _parse(_row(rating='5.0', shelf='read', read='2024/03/01', shelves='uap, favoriter'))[0]
    assert book['author'] == 'Erik Ek'
    assert book['isbns'] == ['9789100000001', '9100000001']
    assert (book['rating'], book['status'], book['year']) == (5, 'read', 1990)
    assert (book['date_read'], book['date_added']) == ('2024-03-01', '2020-07-12')
    assert book['tags'] == ['uap', 'favoriter']


def test_empty_isbn_rating_and_dates():
    book = _parse(_row(isbn='=""', isbn13='=""', original='', shelves='to-read'))[0]
    assert (book['isbns'], book['isbn']) == ([], '')
    assert (book['rating'], book['date_read'], book['year'], book['tags']) == (None, None, 2014, [])


@pytest.mark.parametrize('shelf,rating,status', [
    ('currently-reading', '0', 'reading'), ('did-not-finish', '0', 'dnf'),
    ('egen-hylla', '4', 'read'), ('egen-hylla', '0', 'to-read'),
])
def test_status_from_shelf(shelf, rating, status):
    assert _parse(_row(shelf=shelf, rating=rating))[0]['status'] == status


@pytest.mark.parametrize('content', [b'a,b\n1,2', HEADER.encode('utf-8'), b'\xff\xfe\x00'])
def test_parse_rejects_other_files(content):
    with pytest.raises(goodreads.GoodreadsError):
        goodreads.parse(content)
