"""ISBN-hanteringen (pytest, ingen Odoo)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib import isbn  # noqa: E402


@pytest.mark.parametrize('value', ['91-0-012345-6', '9100123456'])
def test_wrong_check_digit_gives_nothing(value):
    if isbn.to_isbn13(value) is not None:
        pytest.fail(f'{value} borde vara ogiltigt')


def test_isbn10_and_isbn13_are_the_same_edition():
    assert isbn.to_isbn13('0-306-40615-2') == '9780306406157'
    assert isbn.variants('9780306406157') == isbn.variants('0306406152')
    assert '0306406152' in isbn.variants('9780306406157')


def test_check_digit_x():
    assert isbn.to_isbn13('080442957x') == '9780804429573'
    assert {'080442957X', '080442957x'} <= isbn.variants('9780804429573')


def test_979_has_no_isbn10():
    assert isbn.variants('9791090636071') == {'9791090636071'}


@pytest.mark.parametrize('value', ['', None, 'abc', '123', '9780306406158'])
def test_invalid(value):
    assert isbn.variants(value) == set()
