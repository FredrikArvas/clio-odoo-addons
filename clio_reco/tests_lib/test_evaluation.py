"""Tester av utvärderingsverktyget (pytest, ingen Odoo). Påhittade data."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))

import evaluate as cli  # noqa: E402
from lib import evaluation  # noqa: E402

TITLES = ['Alfa', 'Bravo', 'Charlie', 'Delta', 'Echo', 'Foxtrot', 'Golf', 'Hotel',
          'India', 'Juliett', 'Kilo', 'Lima', 'Mike', 'November', 'Oscar', 'Papa']


def _entry(title, rating=5, status='read'):
    return {'title': title, 'author': 'Test Författare', 'rating': rating, 'status': status}


def _entries():
    return {key: [_entry(t, 5 if i % 2 else 3) for i, t in enumerate(TITLES)]
            for key in ('ett', 'två', 'tre')}


def test_snapshot_has_no_names_or_titles():
    snapshot = evaluation.build_snapshot(_entries(), {'ett'})
    text = json.dumps(snapshot)
    assert 'Alfa' not in text and 'ett' not in snapshot['persons']
    assert len(snapshot['halves']) == len(TITLES)
    assert sum(p['family'] for p in snapshot['persons'].values()) == 1


def test_snapshot_keeps_unrated_read_and_wished_apart():
    snapshot = evaluation.build_snapshot(
        {'a': [_entry('Alfa', None), _entry('Bravo', None, 'to-read')]}, set())
    person = snapshot['persons']['p01']
    assert list(person['read'].values()) == [None] and len(person['wished']) == 1


def test_snapshot_rejects_unknown_family_key():
    with pytest.raises(ValueError, match='saknas|utan data'):
        evaluation.build_snapshot(_entries(), {'finns-inte'})


def test_halves_are_stable_and_disjoint():
    assert evaluation.work_half('Alfa (Serie, #1)', 'A B') == evaluation.work_half('Alfa', 'A B')
    snapshot = evaluation.build_snapshot(_entries(), {'ett'})
    tune = evaluation.evaluate(snapshot, evaluation.Variant(), evaluation.TUNE)
    control = evaluation.evaluate(snapshot, evaluation.Variant(), evaluation.CONTROL)
    assert tune and control and not set(tune) & set(control)


def test_changes_are_parsed_and_typed():
    weight, changes = evaluation.parse_changes(['min_overlap=3', 'implicit_weight=1'])
    assert weight == 1.0 and changes == {'min_overlap': 3}


@pytest.mark.parametrize('bad', ['okänd=1', 'limit=3', 'shrinkage', 'min_overlap=abc'])
def test_bad_changes_are_rejected(bad):
    with pytest.raises(ValueError):
        evaluation.parse_changes([bad])


def test_compare_counts_wins_and_losses():
    result = evaluation.compare({1: 1, 2: None, 3: 2}, {1: None, 2: 8, 3: 9})
    assert (result['wins'], result['losses']) == (2, 1)
    assert evaluation.sign_test(0, 0) == 1.0
    assert evaluation.sign_test(10, 0) == pytest.approx(2 / 1024)


def test_compare_rejects_different_tests():
    with pytest.raises(ValueError):
        evaluation.compare({1: 1}, {2: 1})


def test_cli_runs_and_protects_control_half(tmp_path, capsys):
    path = tmp_path / 'underlag.json'
    path.write_text(json.dumps(evaluation.build_snapshot(_entries(), {'ett'})), encoding='utf-8')
    args = ['kor', '--underlag', str(path), '--andra', 'min_overlap=2', '--kontroll']
    cli.main(args)
    with pytest.raises(SystemExit, match='redan prövad'):
        cli.main(args)
    log = cli.read_log(tmp_path / cli.LOG_NAME)
    assert len(log) == 1 and log[0]['halva'] == 'kontroll'
    assert 'mest gillad' in capsys.readouterr().out
