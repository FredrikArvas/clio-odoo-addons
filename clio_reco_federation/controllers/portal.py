"""Delningsvalet och kopplingskoden under Min profil. Bara den inloggades egna uppgifter."""
from odoo import http
from odoo.addons.clio_reco_web.controllers.rate import RecoRatePortal
from odoo.exceptions import UserError
from odoo.http import request

PROFILE_URL = '/my/reco/profile'
RESULTS = ('saved', 'linked', 'failed')


class RecoFederationPortal(RecoRatePortal):

    @http.route()
    def profile_page(self, settings='', federation='', **kw):
        response = super().profile_page(settings=settings, **kw)
        response.qcontext.update(self._federation_values(federation))
        return response

    @http.route('/my/reco/federation', type='http', auth='user', website=True, methods=['POST'])
    def federation_save(self, share=None, **post):
        shown = {int(value) for value in request.httprequest.form.getlist('peer')
                 if value.isdecimal() and len(value) < 10}
        peers = self._federation_peers().filtered(lambda peer: peer.id in shown)
        request.env.user._reco_federation_set_sharing(bool(share), peers)
        return request.redirect(f'{PROFILE_URL}?federation=saved')

    @http.route('/my/reco/federation/link', type='http', auth='user', website=True,
                methods=['POST'])
    def federation_link(self, code='', **post):
        try:
            request.env.user._reco_federation_link(code[:64])
        except UserError:
            return request.redirect(f'{PROFILE_URL}?federation=failed')
        return request.redirect(f'{PROFILE_URL}?federation=linked')

    def _federation_peers(self):
        return request.env['clio.reco.federation.peer'].sudo().search([])

    def _federation_values(self, result):
        user = request.env.user.sudo()
        peers = self._federation_peers()
        is_sharing = bool(user._reco_federation_recipients())
        return {
            'federation_peers': peers,
            'federation_is_sharing': is_sharing,
            'federation_new_peers': peers - user.reco_federation_peer_ids if is_sharing
            else peers.browse(),
            'federation_code': user._reco_federation_code() if is_sharing else False,
            'federation_is_opted_out': user.reco_is_opted_out,
            'federation_result': result if result in RESULTS else '',
        }
