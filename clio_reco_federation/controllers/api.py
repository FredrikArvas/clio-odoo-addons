"""Gränssnittet mot andra Rådgivare. Bara ändringar går att hämta; ingen sökfunktion."""
import json
import logging
import re

from odoo import http
from odoo.http import request

from ..lib.protocol import MAX_PAGE_SIZE, PROTOCOL_VERSION

_logger = logging.getLogger(__name__)

NUMBER_PATTERN = re.compile(r'[0-9]{1,9}')
BEARER = 'Bearer '


class RecoFederationApi(http.Controller):

    @http.route('/reco/federation/v1/changes', type='http', auth='public', methods=['GET'],
                save_session=False)
    def changes(self, since='0', limit=str(MAX_PAGE_SIZE), **kw):
        if not self._is_secure():
            return self._refuse(403, 'https_required')
        peer = self._peer_from_header()
        if not peer:
            return self._refuse(401, 'unknown_key')
        Fetch = request.env['clio.reco.federation.fetch'].sudo()
        if Fetch._is_over_limit(peer):
            return self._refuse(429, 'too_many_requests')
        if not (NUMBER_PATTERN.fullmatch(since) and NUMBER_PATTERN.fullmatch(limit)
                and int(limit) > 0):
            return self._refuse(400, 'bad_parameter')
        changes, next_number, has_more = request.env['clio.reco.federation.publication']._changes(
            peer, int(since), min(int(limit), MAX_PAGE_SIZE))
        Fetch.create({'peer_id': peer.id, 'since': int(since), 'change_count': len(changes)})
        peer._note_fetch(int(since))
        identity = request.env['clio.reco.federation.identity']
        return self._json({
            'protocol': PROTOCOL_VERSION,
            'database': identity._database_uid(),
            'epoch': identity._epoch(),
            'changes': changes,
            'next': next_number,
            'more': has_more,
        })

    def _is_secure(self):
        # Bakom omvänd proxy krävs proxy_mode = True, annars syns anropet som http.
        return request.httprequest.scheme == 'https'

    def _peer_from_header(self):
        header = request.httprequest.headers.get('Authorization', '')
        key = header[len(BEARER):].strip() if header.startswith(BEARER) else ''
        return request.env['clio.reco.federation.peer']._find_by_key(key)

    def _refuse(self, status, error):
        _logger.warning('Federation: anrop nekat (%s) från %s',
                        error, request.httprequest.remote_addr)
        return self._json({'error': error}, status)

    def _json(self, data, status=200):
        return request.make_response(
            json.dumps(data, ensure_ascii=False), status=status,
            headers=[('Content-Type', 'application/json; charset=utf-8'),
                     ('Cache-Control', 'no-store')])
