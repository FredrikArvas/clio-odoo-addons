"""Rena tester av sidläsning och kontroll (pytest, ingen Odoo)."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))

import scrape  # noqa: E402

SITEMAP_URL = 'https://recept.example/sitemap.xml'

HTML = '''<html><body><div id="content">
<h2 class="entry-title">Bröd</h2>
<div class="entry-content">
<p><strong>Scones </strong></p>
<p>170 gr (3 dl) mjölmix <br />2 tsk bakpulver<br>200 gr&nbsp;fil</p>
<p>Blanda allt.</p><div><p>Grädda i 250 grader.</p></div>
<script>var x = "1 dl skräp";</script>
</div><!-- .entry-content -->
</div><div id="primary"><p>9 länkar</p></div></body></html>'''


def _sitemap(*urls):
    body = ''.join(f'<url><loc>{url}</loc></url>' for url in urls)
    return f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>'.encode()


def _recipe(**values):
    return dict({'name': 'Scones', 'yield_text': '', 'instructions': 'Blanda allt.',
                 'ingredients': ['170 gr (3 dl) mjölmix', '2 tsk bakpulver', '200 gr fil']},
                **values)


def test_sitemap_keeps_only_same_site_over_https():
    xml = _sitemap('https://recept.example/a', 'https://annan.example/b',
                   'http://recept.example/c', 'https://recept.example/a')
    assert scrape.parse_sitemap(xml, SITEMAP_URL) == ['https://recept.example/a']


@pytest.mark.parametrize('xml', [b'inte xml', _sitemap(), b'<!DOCTYPE x [<!ENTITY a "b">]><x/>'])
def test_sitemap_rejects_bad_input(xml):
    with pytest.raises(scrape.ScrapeError):
        scrape.parse_sitemap(xml, SITEMAP_URL)


def test_page_text_takes_only_the_content_one_line_per_row():
    title, text = scrape.page_text(HTML)
    assert title == 'Bröd'
    assert text.split('\n') == [
        'Scones', '170 gr (3 dl) mjölmix', '2 tsk bakpulver', '200 gr fil', 'Blanda allt.',
        'Grädda i 250 grader.']


def test_check_approves_lines_that_are_on_the_page():
    _title, text = scrape.page_text(HTML)
    approved, notes = scrape.check_recipes([_recipe()], text)
    assert len(approved) == 1 and notes == []


@pytest.mark.parametrize('line', ['1 ägg', '200 gr', '3 tsk bakpulver'])
def test_check_rejects_invented_or_shortened_lines(line):
    _title, text = scrape.page_text(HTML)
    approved, notes = scrape.check_recipes([_recipe(ingredients=[line])], text)
    assert approved == [] and line in notes[0]


def test_check_reports_amount_lines_left_out():
    _title, text = scrape.page_text(HTML)
    approved, notes = scrape.check_recipes([_recipe(ingredients=['2 tsk bakpulver'])], text)
    assert len(approved) == 1
    assert '170 gr (3 dl) mjölmix; 200 gr fil' in notes[0]


def test_check_counts_each_occurrence():
    text = 'A\n1 ägg\nB\n1 ägg'
    _approved, notes = scrape.check_recipes([_recipe(ingredients=['1 ägg'], instructions='')], text)
    assert notes == ['Rader med mängd som inte kom med i något recept: 1 ägg']


def test_parse_response_cleans_the_answer():
    answer = {'recipes': [_recipe(name=' Scones: ', ingredients=['2  tsk bakpulver', ' '])]}
    data = {'stop_reason': 'end_turn',
            'content': [{'type': 'thinking', 'thinking': ''},
                        {'type': 'text', 'text': json.dumps(answer)}]}
    recipe, = scrape.parse_response(data)
    assert recipe['name'] == 'Scones'
    assert recipe['ingredients'] == ['2 tsk bakpulver']


@pytest.mark.parametrize('data', [
    {'stop_reason': 'refusal'},
    {'stop_reason': 'max_tokens'},
    {'stop_reason': 'end_turn', 'content': [{'type': 'text', 'text': '{'}]},
])
def test_parse_response_rejects_unusable_answers(data):
    with pytest.raises(scrape.ScrapeError):
        scrape.parse_response(data)


def test_overlap():
    assert scrape.overlap(['1 ägg', 'salt'], ['salt', '1 ägg']) == 1.0
    assert scrape.overlap(['1 ägg'], ['2 dl mjölk']) == 0.0
    assert scrape.overlap([], []) == 0.0
