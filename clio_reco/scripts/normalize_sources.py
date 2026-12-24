"""Lokalt steg 1: läs bokkällor i Dropbox → en normaliserad JSON-fil.

Persondata stannar utanför repot: både personkonfigurationen och utdata
pekas ut med argument.

Kör (PowerShell, från repo-roten):
    python clio_reco/scripts/normalize_sources.py `
        --people "$env:USERPROFILE/Dropbox/projekt/Clio-projekt/Clio-Reco/reco_people.json" `
        --out "$env:TEMP/reco_books_normalized.json"

reco_people.json (utanför repo):
    {"datadir": "<mapp med källfiler>",
     "notion_json": "arvas_books_v3.json",
     "bokregister_csv": "Bokregister ....csv",
     "people": [{"label": "Anna", "goodreads_xlsx": "AnnasGoodReads.xlsx"}, ...]}
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib import parsers  # noqa: E402


def build(config: dict) -> dict:
    datadir = Path(config['datadir'])
    works = []
    entries = []
    if config.get('notion_json'):
        works += parsers.read_notion_json(datadir / config['notion_json'])
    if config.get('bokregister_csv'):
        reg_works, reg_entries = parsers.read_bokregister_csv(
            datadir / config['bokregister_csv'], config.get('bokregister_rating_columns'))
        works += reg_works
        entries += reg_entries
    for person in config.get('people', []):
        if person.get('goodreads_xlsx'):
            entries += parsers.read_goodreads_xlsx(datadir / person['goodreads_xlsx'], person['label'])
    return {'works': works, 'entries': entries}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--people', required=True, help='Sökväg till reco_people.json')
    parser.add_argument('--out', required=True, help='Utfil (normaliserad JSON)')
    args = parser.parse_args()
    config = json.loads(Path(args.people).read_text(encoding='utf-8'))
    data = build(config)
    Path(args.out).write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    per_person = Counter(e['person'] for e in data['entries'])
    rated = Counter(e['person'] for e in data['entries'] if e['rating'])
    print(f"Verk: {len(data['works'])}  Rader: {len(data['entries'])}")
    for label in sorted(per_person):
        print(f"  {label}: {per_person[label]} rader, {rated[label]} betyg")


if __name__ == '__main__':
    main()
