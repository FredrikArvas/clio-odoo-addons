"""Open Library-uppslaget (pytest, ingen Odoo, inget nät). Endast påhittade nummer."""
import sys
import urllib.error
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib import openlibrary  # noqa: E402

JPEG = b'\xff\xd8\xff' + b'0' * 2000


def _raise(code):
    def fake(url):
        raise urllib.error.HTTPError(url, code, 'fel', {}, None)
    return fake


def test_clean_isbn():
    assert openlibrary.clean_isbn('978-91-0000000-1') == '9789100000001'
    assert openlibrary.clean_isbn('910000000x') == '910000000X'
    assert openlibrary.clean_isbn('9789100000001 9789100000002') is None
    assert openlibrary.clean_isbn('') is None


def test_only_editions_with_cover_are_returned():
    assert openlibrary.parse_covers({
        'ISBN:9789100000001': {'cover': {'large': 'https://covers.openlibrary.org/b/id/42-L.jpg'}},
        'ISBN:9789100000002': {'title': 'Utan omslag'},
        'ISBN:9789100000003': {'cover': {'large': 'https://example.org/x.jpg'}},
    }) == {'9789100000001': 42}


def test_only_isbn_is_sent(monkeypatch):
    urls = []
    monkeypatch.setattr(openlibrary, '_read', lambda url: urls.append(url) or b'{}')
    assert openlibrary.find_covers(['9789100000001', '9789100000002']) == {}
    assert urls == ['https://openlibrary.org/api/books?bibkeys=ISBN%3A9789100000001'
                    '%2CISBN%3A9789100000002&format=json&jscmd=data']


def test_cover_accepts_only_real_images(monkeypatch):
    for content, expected in ((JPEG, JPEG), (b'<html>' * 500, None), (JPEG[:50], None),
                              (JPEG + b'0' * openlibrary.MAX_IMAGE_BYTES, None)):
        monkeypatch.setattr(openlibrary, '_read', lambda url, c=content: c)
        assert openlibrary.cover(42) == expected


def test_missing_cover_is_none_but_refusal_is_raised(monkeypatch):
    monkeypatch.setattr(openlibrary, '_read', _raise(404))
    assert openlibrary.cover(42) is None
    monkeypatch.setattr(openlibrary, '_read', _raise(429))
    with pytest.raises(urllib.error.HTTPError):
        openlibrary.cover(42)
