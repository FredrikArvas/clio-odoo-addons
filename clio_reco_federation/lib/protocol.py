"""Gränssnittets version och kontroll av det en annan Rådgivare skickar. Ingen Odoo här."""
import uuid

PROTOCOL_VERSION = 1
MAX_PAGE_SIZE = 500
MAX_TEXT = 500
MAX_LIST = 20
MAX_NUMBER = 999999999


def _require(condition, what):
    if not condition:
        raise ValueError(what)


def _number(value, what, low=0):
    _require(type(value) is int and low <= value <= MAX_NUMBER, what)
    return value


def _identifier(value, what):
    _require(isinstance(value, str) and len(value) == 36, what)
    return str(uuid.UUID(value))


def _text(value):
    return value[:MAX_TEXT] if isinstance(value, str) else False


def _texts(value):
    items = value[:MAX_LIST] if isinstance(value, list) else []
    return [item[:MAX_TEXT] for item in items if isinstance(item, str)]


def _work_keys(value):
    """Bara kända nycklar av rätt slag sparas; allt annat släpps."""
    _require(isinstance(value, dict), 'work')
    tmdb = value.get('tmdb')
    return {
        'type': _text(value.get('type')),
        'tmdb': tmdb if type(tmdb) is int and 0 < tmdb <= MAX_NUMBER else False,
        'isbn': _texts(value.get('isbn')),
        'titles': _texts(value.get('titles')),
        'author': _text(value.get('author')),
    }


def _change(value):
    _require(isinstance(value, dict), 'change')
    deleted = value.get('deleted')
    _require(isinstance(deleted, bool), 'deleted')
    change = {'seq': _number(value.get('seq'), 'seq', 1),
              'id': _identifier(value.get('id'), 'id'), 'deleted': deleted}
    if deleted:
        return change
    scale = value.get('scale')
    _require(isinstance(scale, list) and len(scale) == 2, 'scale')
    low, high = _number(scale[0], 'scale'), _number(scale[1], 'scale')
    score = _number(value.get('score'), 'score')
    _require(low < high and low <= score <= high, 'score')
    change.update(person=_identifier(value.get('person'), 'person'),
                  work=_work_keys(value.get('work')), score=score, scale=[low, high])
    return change


def parse_page(data, since):
    """Kontrollerar ett svar på "vad har hänt sedan `since`". ValueError om något är fel."""
    _require(isinstance(data, dict), 'svaret')
    _require(data.get('protocol') == PROTOCOL_VERSION, 'okänd protokollversion')
    changes, more = data.get('changes'), data.get('more')
    _require(isinstance(changes, list) and len(changes) <= MAX_PAGE_SIZE, 'changes')
    _require(isinstance(more, bool), 'more')
    parsed = [_change(change) for change in changes]
    numbers = [change['seq'] for change in parsed]
    _require(numbers == sorted(set(numbers)) and all(number > since for number in numbers),
             'löpnummer i fel ordning')
    next_number = _number(data.get('next'), 'next')
    _require(next_number == (numbers[-1] if numbers else since), 'next')
    _require(numbers or not more, 'more utan ändringar')
    return {'database': _identifier(data.get('database'), 'database'),
            'epoch': _identifier(data.get('epoch'), 'epoch'),
            'changes': parsed, 'next': next_number, 'more': more}
