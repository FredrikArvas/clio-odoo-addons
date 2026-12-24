"""Skapa portalanvändare, personmappning, smakgrupp och maskinkonto (odoo shell).

Personuppgifter ligger i en JSON-fil utanför repot (RECO_PEOPLE_FILE):
    {"group": "Familjen X",
     "machine_login": "import-xyz",
     "people": [{"label": "Anna", "name": "Anna X", "email": "anna.test@example.se",
                 "goodreads_xlsx": "...", "netflix_profile": "Anna",
                 "filemaker_pers_id": null}]}

Inga lösenord sätts. Befintliga användare (samma login) återanvänds och ändras
inte, utöver att de läggs i gruppen och får en mappning.

    docker exec -i -e RECO_PEOPLE_FILE=/tmp/reco/people.json -e RECO_DRY_RUN=1 \
        odoo19-odoo-1 odoo shell -c /etc/odoo/odoo.conf -d examensbyran_t3 --no-http \
        < clio_reco/scripts/setup_people.py
"""
import json
import os

DRY_RUN = os.environ.get('RECO_DRY_RUN', '1') != '0'
with open(os.environ['RECO_PEOPLE_FILE'], encoding='utf-8') as handle:
    config = json.load(handle)

Users = env['res.users'].with_context(no_reset_password=True)  # noqa: F821
portal = env.ref('base.group_portal')  # noqa: F821
report = []


def ensure_user(login, name, is_machine=False):
    user = Users.search([('login', '=', login)], limit=1)
    if user:
        report.append(f'finns: {login}')
        return user
    report.append(f'skapas: {login}')
    if DRY_RUN:
        return Users.browse()
    return Users.create({'name': name, 'login': login, 'email': login if '@' in login else False,
                         'group_ids': [(6, 0, [portal.id])], 'reco_is_machine': is_machine})


members = env['res.users']  # noqa: F821
for person in config['people']:
    user = ensure_user(person['email'], person['name'])
    members |= user
    if not user:
        continue
    mapping = env['clio.reco.person.map'].search([('user_id', '=', user.id)])  # noqa: F821
    vals = {'label': person['label'],
            'goodreads_source': person.get('goodreads_xlsx') or False,
            'netflix_profile': person.get('netflix_profile') or False,
            'filemaker_pers_id': person.get('filemaker_pers_id') or False}
    if mapping:
        mapping.write(vals)
    else:
        env['clio.reco.person.map'].create(dict(vals, user_id=user.id))  # noqa: F821

if config.get('machine_login'):
    ensure_user(config['machine_login'], config['machine_login'], is_machine=True)

if not DRY_RUN:
    group = env['clio.reco.group'].search([('name', '=', config['group'])], limit=1)  # noqa: F821
    if not group:
        group = env['clio.reco.group'].create({'name': config['group'], 'kind': 'family'})  # noqa: F821
    group.member_ids = [(4, uid) for uid in members.ids]
    report.append(f"grupp {config['group']}: {len(group.member_ids)} medlemmar")

print('\n'.join(report))
if DRY_RUN:
    env.cr.rollback()  # noqa: F821
    print('DRY RUN — inget skrivet')
else:
    env.cr.commit()  # noqa: F821
    print('KLART — committat')
