"""Frys underlag och pröva inställningar i motorn. Körs lokalt, ingen Odoo.

Frys (en gång per dataläge):
  python evaluate.py frys --csv <mapp med goodreads_*_all.csv> --ut <datamapp> --slakt a,b,c
Kör på justeringshalvan:
  python evaluate.py kor --underlag <fil.json> --andra shrinkage=3
Pröva den valda ändringen på kontrollhalvan (en gång):
  python evaluate.py kor --underlag <fil.json> --andra shrinkage=3 --kontroll

Ögonblicksbild och loggbok innehåller persondata i pseudonym form och ska
ligga utanför git.
"""
import argparse
import csv
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib import evaluation, group_evaluation, parsers  # noqa: E402

LOG_NAME = 'loggbok.csv'
GROUP_LOG_NAME = 'grupplogg.csv'
GROUP_FIELDS = ['datum', 'underlag', 'halva', 'variant', 'forsok', 'hittbar', 'topp8',
                'avvikare', 'ovriga', 'beslut']
LOG_FIELDS = ['datum', 'underlag', 'halva', 'variant', 'forsok', 'hittbar', 'topp8',
              'topp8_nuvarande', 'topp8_mest_gillad', 'vunna', 'forlorade', 'p', 'beslut']


def freeze(args) -> None:
    csv_dir = Path(args.csv)
    keys = sorted(p.name[len('goodreads_'):-len('_all.csv')]
                  for p in csv_dir.glob('goodreads_*_all.csv'))
    keys = [k for k in keys if k != 'alla']
    if not keys:
        raise SystemExit(f'Inga goodreads_*_all.csv i {csv_dir}')
    entries = {k: parsers.read_goodreads_csv(csv_dir, k, k)[1] for k in keys}
    snapshot = evaluation.build_snapshot(entries, set(filter(None, args.slakt.split(','))))
    text = json.dumps(snapshot, sort_keys=True, separators=(',', ':'))
    digest = hashlib.sha256(text.encode('utf-8')).hexdigest()[:8]
    out = Path(args.ut)
    out.mkdir(parents=True, exist_ok=True)
    target = out / f'underlag_{datetime.now():%Y-%m-%d}_{digest}.json'
    target.write_text(text, encoding='utf-8')
    print(f'{len(keys)} personer, {len(snapshot["halves"])} verk → {target}')


def read_log(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding='utf-8-sig', newline='') as handle:
        return list(csv.DictReader(handle, delimiter=';'))


def append_log(path: Path, row: dict, fields: list = LOG_FIELDS) -> None:
    is_new = not path.exists()
    with path.open('a', encoding='utf-8-sig' if is_new else 'utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fields, delimiter=';')
        if is_new:
            writer.writeheader()
        writer.writerow(row)


def check_control(log: list[dict], snapshot_name: str, label: str) -> int:
    """Stoppar omkörning på kontrollhalvan. Returnerar antal tidigare prövningar."""
    used = [r for r in log if r['halva'] == evaluation.CONTROL]
    if any(r['underlag'] == snapshot_name and r['variant'] == label for r in used):
        raise SystemExit('Den varianten är redan prövad på kontrollhalvan. Se loggboken.')
    return len(used)


def run(args) -> None:
    path = Path(args.underlag)
    snapshot = json.loads(path.read_text(encoding='utf-8'))
    weight, changes = evaluation.parse_changes(args.andra)
    variant = evaluation.Variant(args.metod, args.grupp, weight, changes)
    half = evaluation.CONTROL if args.kontroll else evaluation.TUNE
    log_path = path.parent / LOG_NAME
    if args.kontroll:
        earlier = check_control(read_log(log_path), path.name, variant.label())
        print(f'Kontrollhalvan har använts {earlier} gånger tidigare.')
    results = evaluation.evaluate(snapshot, variant, half)
    current = evaluation.evaluate(snapshot, evaluation.Variant(), half)
    popular = evaluation.evaluate(snapshot, evaluation.Variant(method='popular'), half)
    report(log_path, path.name, half, variant, results, current, popular)


def report(log_path, snapshot_name, half, variant, results, current, popular) -> None:
    mine, now, pop = map(evaluation.summarize, (results, current, popular))
    against = evaluation.compare(results, current)
    against_popular = evaluation.compare(results, popular)
    print(f'{variant.label()}  ({half}, {mine["tests"]} försök)')
    print(f'  hittbar {mine["findable"]:.1%}   topp 8 {mine["top"]:.1%}')
    for name, other, diff in (('nuvarande motor', now, against),
                              ('mest gillad', pop, against_popular)):
        print(f'  mot {name} ({other["top"]:.1%}): vann {diff["wins"]}, '
              f'förlorade {diff["losses"]}, p = {diff["p"]:.2f}')
    append_log(log_path, {
        'datum': f'{datetime.now():%Y-%m-%d %H:%M}', 'underlag': snapshot_name, 'halva': half,
        'variant': variant.label(), 'forsok': mine['tests'],
        'hittbar': f'{mine["findable"]:.3f}', 'topp8': f'{mine["top"]:.3f}',
        'topp8_nuvarande': f'{now["top"]:.3f}', 'topp8_mest_gillad': f'{pop["top"]:.3f}',
        'vunna': against['wins'], 'forlorade': against['losses'],
        'p': f'{against["p"]:.3f}', 'beslut': ''})


def _share(value) -> str:
    return '–' if value is None else f'{value:.1%}'


def run_groups(args) -> None:
    path = Path(args.underlag)
    snapshot = json.loads(path.read_text(encoding='utf-8'))
    weight, changes = evaluation.parse_changes(args.andra)
    variant = evaluation.Variant(pool=args.grupp, implicit_weight=weight, changes=changes)
    half = evaluation.CONTROL if args.kontroll else evaluation.TUNE
    log_path = path.parent / GROUP_LOG_NAME
    labels = {size: f'storlek={size} strategi={args.strategi} {variant.label()} '
                    f'max={args.max_forsok}' for size in args.storlekar}
    if args.kontroll:
        log = read_log(log_path)
        for label in labels.values():
            check_control(log, path.name, label)
    print(f'Strategi {args.strategi} ({half}). Topp 8; "avvikare" = verk som bara den '
          'mest avvikande medlemmen gillar.')
    for size, label in labels.items():
        results = group_evaluation.evaluate_groups(
            snapshot, size, args.strategi, half, variant, args.max_forsok)
        mine = group_evaluation.summarize_groups(results)
        print(f'  {size} personer: {mine["tests"]} försök, hittbar {mine["findable"]:.1%}, '
              f'topp 8 {mine["top"]:.1%}, avvikare {_share(mine["outlier"])}, '
              f'övriga {_share(mine["others"])}', flush=True)
        append_log(log_path, {
            'datum': f'{datetime.now():%Y-%m-%d %H:%M}', 'underlag': path.name, 'halva': half,
            'variant': label, 'forsok': mine['tests'], 'hittbar': f'{mine["findable"]:.3f}',
            'topp8': f'{mine["top"]:.3f}', 'avvikare': _share(mine['outlier']),
            'ovriga': _share(mine['others']), 'beslut': ''}, GROUP_FIELDS)


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(required=True)
    frys = commands.add_parser('frys')
    frys.add_argument('--csv', required=True)
    frys.add_argument('--ut', required=True)
    frys.add_argument('--slakt', required=True, help='profilnycklar, kommaseparerade')
    frys.set_defaults(handler=freeze)
    kor = commands.add_parser('kor')
    kor.add_argument('--underlag', required=True)
    kor.add_argument('--andra', nargs='*', default=[], metavar='namn=värde')
    kor.add_argument('--metod', choices=evaluation.METHODS, default='motor')
    kor.add_argument('--grupp', choices=evaluation.POOLS, default='alla')
    kor.add_argument('--kontroll', action='store_true')
    kor.set_defaults(handler=run)
    group = commands.add_parser('grupper')
    group.add_argument('--underlag', required=True)
    group.add_argument('--storlekar', nargs='+', type=int, default=[2, 3, 4, 5, 6])
    group.add_argument('--strategi', choices=group_evaluation.STRATEGIES, default='medel')
    group.add_argument('--andra', nargs='*', default=[], metavar='namn=värde')
    group.add_argument('--grupp', choices=evaluation.POOLS, default='alla',
                       help='vilka som får vara smaktvillingar')
    group.add_argument('--max-forsok', type=int, default=group_evaluation.MAX_TESTS)
    group.add_argument('--kontroll', action='store_true')
    group.set_defaults(handler=run_groups)
    args = parser.parse_args(argv)
    args.handler(args)


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    main()
