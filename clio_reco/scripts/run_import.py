"""Serversteg 2: importera normaliserad JSON i Odoo (körs i `odoo shell`).

Miljövariabler:
    RECO_IMPORT_FILE  sökväg (i containern) till normaliserad JSON
    RECO_DRY_RUN      '1' (standard) = inget skrivs, '0' = skriv och committa

Exempel på servern:
    docker exec -i -e RECO_IMPORT_FILE=/tmp/reco/books.json -e RECO_DRY_RUN=1 \
        odoo19-odoo-1 odoo shell -c /etc/odoo/odoo.conf -d examensbyran_t3 --no-http \
        < clio_reco/scripts/run_import.py

Kräver att personmappningen finns (scripts/setup_people.py).
"""
import json
import os

DRY_RUN = os.environ.get('RECO_DRY_RUN', '1') != '0'
PATH = os.environ['RECO_IMPORT_FILE']

with open(PATH, encoding='utf-8') as handle:
    data = json.load(handle)

# Torrkörning = riktig körning i samma transaktion som sedan rullas tillbaka.
# Då ser radimporten de verk som verksimporten skulle skapa, och siffrorna blir exakta.
importer = env['clio.reco.import']  # noqa: F821 — `env` finns i odoo shell
work_stats = importer.import_works(data['works'], 'book')
entry_stats = importer.import_entries(data['entries'], 'book')

print('VERK', json.dumps(work_stats, ensure_ascii=False))
print('RADER', json.dumps(entry_stats, ensure_ascii=False))
rows = entry_stats['rows'] - entry_stats['unknown_person']
if rows:
    print('MATCHNINGSGRAD %.1f %% (%d auto mot befintliga/nyimporterade verk, %d nya verk), %d i kö' % (
        100.0 * entry_stats['matched'] / rows, entry_stats['matched'] - entry_stats['created_work'],
        entry_stats['created_work'], entry_stats['queued']))

if DRY_RUN:
    env.cr.rollback()  # noqa: F821
    print('DRY RUN — inget skrivet')
else:
    env.cr.commit()  # noqa: F821
    print('KLART — committat')
