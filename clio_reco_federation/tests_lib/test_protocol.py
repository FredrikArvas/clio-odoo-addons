import sys
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import protocol  # noqa: E402

DATABASE, EPOCH, ITEM, PERSON = (str(uuid.UUID(int=number)) for number in range(1, 5))


def page(changes=None, **extra):
    changes = [change()] if changes is None else changes
    data = {'protocol': 1, 'database': DATABASE, 'epoch': EPOCH, 'changes': changes,
            'next': changes[-1]['seq'] if changes else 0, 'more': False}
    data.update(extra)
    return data


def change(**extra):
    data = {'seq': 1, 'id': ITEM, 'deleted': False, 'person': PERSON, 'score': 4, 'scale': [1, 5],
            'work': {'type': 'book', 'tmdb': False, 'isbn': [], 'titles': ['T'], 'author': 'A'}}
    data.update(extra)
    return data


def test_valid_page():
    parsed = protocol.parse_page(page(), 0)
    assert parsed['changes'][0]['score'] == 4 and parsed['next'] == 1


def test_unknown_fields_are_dropped():
    work = dict(change()['work'], name_of_person='Anna')
    parsed = protocol.parse_page(page([change(work=work, comment='hej')]), 0)['changes'][0]
    assert 'comment' not in parsed and 'name_of_person' not in parsed['work']


def test_deleted_change_holds_only_id():
    parsed = protocol.parse_page(page([change(deleted=True)]), 0)['changes'][0]
    assert set(parsed) == {'seq', 'id', 'deleted'}


@pytest.mark.parametrize('data', [
    None, [], page(protocol=2), page(database='x'), page(next=7), page(more='nej'),
    page([], more=True), page([change(score=9)]), page([change(score=True)]),
    page([change(scale=[5, 1])]), page([change(person=None)]), page([change(id='1')]),
    page([change(), change()]), page([change()] * 501), page([change(work='bok')]),
])
def test_invalid_page(data):
    with pytest.raises(ValueError):
        protocol.parse_page(data, 0)


def test_old_number_is_rejected():
    with pytest.raises(ValueError):
        protocol.parse_page(page(), 1)
