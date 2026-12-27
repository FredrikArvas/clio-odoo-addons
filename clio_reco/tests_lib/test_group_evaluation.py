"""Tester av grupputvärderingen (pytest, ingen Odoo). Påhittade data."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))

import evaluate as cli  # noqa: E402
from lib import evaluation, group_evaluation as ge  # noqa: E402
from lib.engine_core import Signal  # noqa: E402


def _snapshot():
    """p01–p03 har lika smak, p04 motsatt. p05–p06 är tvillingar utanför släkten."""
    works = range(1, 25)
    alike = {str(w): 5 if w % 3 else 2 for w in works}
    opposite = {str(w): 2 if w % 3 else 5 for w in works}
    persons = {f'p0{i}': {'family': i <= 4, 'wished': [],
                          'read': dict(opposite if i in (4, 6) else alike)}
               for i in range(1, 7)}
    return {'persons': persons,
            'halves': {str(w): (evaluation.TUNE, evaluation.CONTROL)[w % 2] for w in works}}


def test_outlier_is_the_one_with_different_taste():
    signals = evaluation.signals_from(_snapshot(), 0.4)
    assert ge.outlier(signals, ('p01', 'p02', 'p04')) == 'p04'


def test_interleave_rotates_and_removes_duplicates():
    assert ge.interleave([[1, 2], [2, 3]]) == [1, 2, 3]
    assert ge.interleave([[1, 2], [3]], start=1) == [3, 1, 2]
    assert ge.interleave([[], []]) == []


@pytest.mark.parametrize('strategy', ge.STRATEGIES)
def test_every_strategy_runs_and_sample_is_stable(strategy):
    first = ge.evaluate_groups(_snapshot(), 3, strategy, evaluation.TUNE, limit=10)
    again = ge.evaluate_groups(_snapshot(), 3, strategy, evaluation.TUNE, limit=10)
    assert len(first) == 10 and first == again


def test_pairs_have_no_outlier():
    summary = ge.summarize_groups(
        ge.evaluate_groups(_snapshot(), 2, 'medel', evaluation.TUNE, limit=10))
    assert summary['outlier'] is None and summary['others'] is None


def test_outlier_and_others_are_counted_apart():
    rows = [{'position': 1, 'outlier_likes': False, 'others_like': True},
            {'position': None, 'outlier_likes': True, 'others_like': False}]
    summary = ge.summarize_groups(rows)
    assert (summary['outlier'], summary['others'], summary['top']) == (0.0, 1.0, 0.5)


@pytest.mark.parametrize('size, strategy', [(1, 'medel'), (5, 'medel'), (3, 'lotta')])
def test_bad_size_or_strategy_is_rejected(size, strategy):
    with pytest.raises(ValueError):
        ge.evaluate_groups(_snapshot(), size, strategy, evaluation.TUNE)


def test_cli_logs_and_protects_control_half(tmp_path):
    path = tmp_path / 'underlag.json'
    path.write_text(json.dumps(_snapshot()), encoding='utf-8')
    args = ['grupper', '--underlag', str(path), '--storlekar', '3', '--kontroll']
    cli.main(args)
    with pytest.raises(SystemExit, match='redan prövad'):
        cli.main(args)
    assert len(cli.read_log(tmp_path / cli.GROUP_LOG_NAME)) == 1
