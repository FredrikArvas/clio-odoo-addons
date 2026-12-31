"""Hämtning: frågar varje källa efter ändringar och lagrar dem lokalt."""
import json
import logging
from datetime import timedelta

import requests

from odoo import api, fields, models

from ..lib import protocol

_logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 30
MAX_RESPONSE_BYTES = 5 * 1024 * 1024
MAX_PAGES_PER_RUN = 1000
MAX_PERSONS_PER_PEER = 10000
MAX_RATINGS_PER_PEER = 200000
DAYS_WITHOUT_CONTACT = 30


class FetchError(Exception):
    """Källan gick inte att nå, eller svarade med något vi inte tar emot."""


class ClioRecoFederationHarvest(models.AbstractModel):
    _name = 'clio.reco.federation.harvest'
    _description = 'Federation: hämtning'

    @api.model
    def _run(self):
        """Det schemalagda jobbet."""
        peers = self.env['clio.reco.federation.peer'].sudo().search([])
        for peer in peers:
            self._harvest_peer(peer)
        self._expire(peers)
        Rating = self.env['clio.reco.federation.remote.rating'].sudo()
        Rating.search([('work_id', '=', False)])._match()
        selection = self.env['clio.reco.federation.selection']
        self.env['clio.reco.federation.remote.person']._flag_identical_profiles(
            selection._minimum_ratings())

    @api.model
    def _harvest_peer(self, peer):
        if not (peer.active and peer.url and peer.remote_api_key):
            return
        try:
            for _page in range(MAX_PAGES_PER_RUN):
                if not self._fetch_page(peer):
                    break
        except FetchError as error:
            _logger.warning('Federation: hämtning från %s misslyckades: %s', peer.name, error)
            peer.last_fetch_error = str(error)
        else:
            peer.last_fetch_error = False
        self._commit(0)

    @api.model
    def _fetch_page(self, peer):
        """Lagrar en sida och numret tillsammans. Returnerar om det finns mer."""
        since = peer.last_number
        try:
            page = protocol.parse_page(self._request_page(peer, since), since)
        except ValueError as error:
            raise FetchError(f'ogiltigt svar ({error})') from error
        identity = self.env['clio.reco.federation.identity']
        if page['database'] == identity._database_uid():
            raise FetchError('adressen går till den här databasen')
        source = (page['database'], page['epoch'])
        if peer.epoch and source != (peer.remote_database_uid, peer.epoch):
            # Återställd eller utbytt källa: gamla nummer gäller inte, allt laddas om.
            peer._forget_remote()
            return True
        with self.env.cr.savepoint():
            self._store(peer, page['changes'])
            peer.write({'last_number': page['next'], 'remote_database_uid': source[0],
                        'epoch': source[1], 'last_contact': fields.Datetime.now()})
        self._commit(len(page['changes']))
        return page['more']

    @api.model
    def _request_page(self, peer, since):
        if not peer.url.startswith('https://'):
            raise FetchError('adressen måste börja med https://')
        try:
            # Ingen omdirigering: nyckeln får inte följa med till en annan adress.
            with requests.get(
                    f'{peer.url.rstrip("/")}/reco/federation/v1/changes',
                    params={'since': since, 'limit': protocol.MAX_PAGE_SIZE},
                    headers={'Authorization': f'Bearer {peer.remote_api_key}'},
                    timeout=TIMEOUT_SECONDS, allow_redirects=False, stream=True) as response:
                if response.status_code != 200:
                    raise FetchError(f'svarskod {response.status_code}')
                body = bytearray()
                for chunk in response.iter_content(65536):
                    body += chunk
                    if len(body) > MAX_RESPONSE_BYTES:
                        raise FetchError('svaret är för stort')
        except requests.RequestException as error:
            raise FetchError(f'ingen kontakt ({type(error).__name__})') from error
        try:
            return json.loads(body)
        except ValueError as error:
            raise FetchError('svaret är inte JSON') from error

    @api.model
    def _store(self, peer, changes):
        """Lägger in, ändrar och raderar. Samma ändring två gånger ger samma resultat."""
        Rating = self.env['clio.reco.federation.remote.rating'].sudo()
        existing = {rating.item_uid: rating for rating in Rating.search(
            [('peer_id', '=', peer.id), ('item_uid', 'in', [change['id'] for change in changes])])}
        removed = Rating
        for change in changes:
            if change['deleted'] and change['id'] in existing:
                removed |= existing.pop(change['id'])
        removed.unlink()
        live = [change for change in changes if not change['deleted']]
        persons = self._persons(peer, {change['person'] for change in live})
        stored = Rating
        for change in live:
            values = {'person_id': persons[change['person']].id, 'work_keys': change['work'],
                      'score': change['score'], 'scale_min': change['scale'][0],
                      'scale_max': change['scale'][1]}
            rating = existing.get(change['id'])
            if rating:
                rating.write(values)
            else:
                rating = Rating.create(dict(
                    values, peer_id=peer.id, item_uid=change['id'], match_state='missing'))
            stored |= rating
        stored._match()
        self._drop_empty_persons(peer)
        self._check_limits(peer)

    @api.model
    def _persons(self, peer, uids):
        Person = self.env['clio.reco.federation.remote.person'].sudo()
        persons = {person.person_uid: person for person in Person.search(
            [('peer_id', '=', peer.id), ('person_uid', 'in', sorted(uids))])}
        for person in Person.create(
                [{'peer_id': peer.id, 'person_uid': uid} for uid in sorted(uids - set(persons))]):
            persons[person.person_uid] = person
        return persons

    @api.model
    def _drop_empty_persons(self, peer):
        self.env['clio.reco.federation.remote.person'].sudo().search(
            [('peer_id', '=', peer.id), ('rating_ids', '=', False)]).unlink()

    @api.model
    def _check_limits(self, peer):
        domain = [('peer_id', '=', peer.id)]
        persons = self.env['clio.reco.federation.remote.person'].sudo().search_count(domain)
        ratings = self.env['clio.reco.federation.remote.rating'].sudo().search_count(domain)
        if persons > MAX_PERSONS_PER_PEER or ratings > MAX_RATINGS_PER_PEER:
            raise FetchError('gränsen för antal personer eller betyg är nådd')

    @api.model
    def _expire(self, peers):
        limit = fields.Datetime.now() - timedelta(days=DAYS_WITHOUT_CONTACT)
        for peer in peers.filtered(lambda p: p.last_contact and p.last_contact < limit):
            _logger.warning('Federation: ingen kontakt med %s på %s dagar, dess data raderas',
                            peer.name, DAYS_WITHOUT_CONTACT)
            peer._forget_remote()

    @api.model
    def _commit(self, processed):
        """Sparar sida för sida i det schemalagda jobbet; annars sparar anroparen."""
        if self.env.context.get('ir_cron_progress_id'):
            self.env['ir.cron']._commit_progress(processed)
