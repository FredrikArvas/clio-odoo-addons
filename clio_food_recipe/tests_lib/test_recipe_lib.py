"""Rena tester av ingredienstolkning och bedömning (pytest, ingen Odoo).

Kör: python -m pytest clio_food_recipe/tests_lib -q
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'clio_food_recipe' / 'lib'))
sys.path.insert(0, str(ROOT / 'clio_food' / 'lib'))

from card_reader import (  # noqa: E402
    CardError, build_headers, build_request, parse_response, usable_models)
from evaluate import evaluate, expand  # noqa: E402
from ingredients import (  # noqa: E402
    build_vocabulary, commented_lines, is_harmless, match_line, split_lines, without_comments)
from resolve import EXCLUDING, effective_rule  # noqa: E402

ITEMS = [
    (1, 'Nötter', None), (2, 'Jordnötter', 'jordnöt'), (3, 'Mjölk och mejeri', None),
    (4, 'Grädde', None), (5, 'Vete', None), (6, 'Mjöl', None), (7, 'Räkor', None),
    (8, 'Ost', None), (9, 'Ostron', None), (10, 'Smör', None), (11, 'Alkohol', 'vin'),
    (12, 'Hasselnötter', None), (13, 'Nötkött', None), (14, 'Laktos', None),
]
VOCABULARY = build_vocabulary(ITEMS)


def test_split_lines_drops_bullets_and_headings():
    text = '- 2 dl grädde\n\nTill såsen:\n• salt\n1) 100 g räkor\n1.5 dl mjölk'
    assert split_lines(text) == ['2 dl grädde', 'salt', '100 g räkor', '1.5 dl mjölk']


def test_commented_lines_are_skipped():
    text = '# Till såsen\n2 dl grädde\n  // servera varm\n- # Topping\n1 msk olja // raps'
    assert split_lines(text) == ['2 dl grädde', '1 msk olja // raps']
    assert without_comments(text) == ['2 dl grädde', '1 msk olja // raps']
    assert commented_lines(text) == {'Till såsen', 'servera varm', 'Topping'}


def test_match_words_compounds_and_stems():
    cases = {
        '2 dl vispgrädde': {4}, '3 dl mjölk': {3}, '2 msk vetemjöl': {5, 6},
        '150 g räkor': {7}, '1 burk räksmörgåsröra': {7}, '6 ostron': {9},
        'riven parmesanost': {8}, '50 g hasselnötskärnor': {12},
        '1 msk jordnötssmör': {2}, '500 g nötfärs': {13},
    }
    for line, expected in cases.items():
        assert match_line(line, VOCABULARY) == expected, line


def test_known_false_hits_are_not_matched():
    for line in ('4 dl kokosmjölk', '1 msk vinäger', '1 st muskotnöt'):
        assert match_line(line, VOCABULARY) == set(), line


def test_harmless_needs_every_word_to_be_known():
    assert is_harmless('1 tsk salt och peppar')
    assert not is_harmless('salt och pinjekärnor')
    assert not is_harmless('2 dl')


PARENTS = {1: None, 2: 1, 3: None, 4: 3, 8: 3, 14: 3}
CONTAINS = {4: [14], 8: [14], 20: [8, 1]}


def _evaluate(item_ids, rules):
    return evaluate(item_ids, {'g': rules}, PARENTS, CONTAINS, effective_rule, EXCLUDING)


def test_family_allergy_blocks_member():
    assert _evaluate([2], {1: 'allergy'})['blocked'] == [('g', 2, 'allergy')]


def test_composite_and_family_content_is_expanded():
    assert expand([20], PARENTS, CONTAINS) == {20, 8, 1, 14}
    assert ('g', 14, 'intolerance') in _evaluate([4], {14: 'intolerance'})['blocked']


def test_generic_family_ingredient_asks_for_a_check():
    found = _evaluate([1], {2: 'allergy'})
    assert not found['blocked']
    assert found['check'] == [('g', 2, 'allergy')]


def test_tolerated_item_is_not_blocked():
    found = _evaluate([2], {1: 'allergy', 2: 'ok'})
    assert found == {'blocked': [], 'check': [], 'avoid': []}


def test_dislike_is_reported_but_does_not_block():
    found = _evaluate([2], {2: 'dislike'})
    assert found['avoid'] == [('g', 2, 'dislike')]
    assert not found['blocked']


def _answer(payload, stop='end_turn'):
    return {'stop_reason': stop, 'content': [{'type': 'text', 'text': payload}]}


def test_card_request_has_images_and_schema():
    body = build_request([b'abc'], 'modell')
    image, text = body['messages'][0]['content']
    assert image['source'] == {'type': 'base64', 'media_type': 'image/jpeg', 'data': 'YWJj'}
    assert text['type'] == 'text'
    assert body['output_config']['format']['schema']['additionalProperties'] is False


def test_card_answer_is_parsed():
    payload = '{"title": " Sås ", "ingredients": ["2 dl grädde", " "], "instructions": "Koka."}'
    assert parse_response(_answer(payload)) == {
        'title': 'Sås', 'ingredients': ['2 dl grädde'], 'instructions': 'Koka.'}


@pytest.mark.parametrize('data', [
    _answer('', 'refusal'), _answer('{', 'max_tokens'), _answer('inte json'),
    _answer('{"title": "x"}'), _answer('{"title": "", "ingredients": [], "instructions": ""}'),
])
def test_unusable_card_answers_raise(data):
    with pytest.raises(CardError):
        parse_response(data)


@pytest.mark.parametrize('model, effort, fallbacks', [
    ('claude-haiku-5-5', True, False),
    ('claude-haiku-4-5-20251001', False, False),
    ('claude-sonnet-5-6', True, True),
    ('claude-opus-4-8', True, False),
])
def test_card_request_follows_the_model(model, effort, fallbacks):
    body = build_request([b'abc'], model)
    assert ('effort' in body['output_config']) is effort
    assert ('fallbacks' in body) is fallbacks
    assert ('anthropic-beta' in build_headers('k', body)) is fallbacks


def test_only_models_that_can_do_the_job_are_offered():
    yes, no = {'supported': True}, {'supported': False}
    data = {'data': [
        {'id': 'a', 'display_name': 'A',
         'capabilities': {'image_input': yes, 'structured_outputs': yes}},
        {'id': 'b', 'capabilities': {'image_input': no, 'structured_outputs': yes}},
        {'id': 'c', 'capabilities': None},
    ]}
    assert usable_models(data) == [('a', 'A')]
