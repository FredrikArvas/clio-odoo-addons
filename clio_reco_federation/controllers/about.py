"""Publik beskrivning av delningen, och notisen på förslagssidan."""
from odoo import http
from odoo.addons.clio_reco_web.controllers.portal import RecoPortal
from odoo.http import request

SOURCE_URL = 'https://github.com/FredrikArvas/clio-odoo-addons'
# Den som kör en ändrad kopia pekar ut sitt eget kodförråd (AGPL-3).
SOURCE_URL_PARAM = 'clio_reco_federation.source_url'


class RecoFederationAbout(http.Controller):

    @http.route('/reco/federation', type='http', auth='public', website=True, methods=['GET'])
    def about(self, **kw):
        peers = []
        if not request.env.user._is_public():
            peers = request.env['clio.reco.federation.peer'].sudo().search_read(
                [], ['name', 'operator'])
        source_url = request.env['ir.config_parameter'].sudo().get_param(SOURCE_URL_PARAM) or ''
        return request.render('clio_reco_federation.about', {
            'page_name': 'reco', 'peers': peers,
            'source_url': source_url if source_url.startswith('https://') else SOURCE_URL,
        })


class RecoFederationAdvise(RecoPortal):

    def _add_recommendations(self, values):
        super()._add_recommendations(values)
        persons = request.env['res.users'].browse(sorted(values['selected']))
        sources = request.env['clio.reco.engine']._federation_sources(persons).sudo()
        rating = request.env['clio.reco.federation.remote.rating'].sudo()
        values['federation_sources'] = [
            source.name for source in sources
            if values['recommendations'] and rating.search_count(
                [('peer_id', '=', source.id), ('work_id', '!=', False)], limit=1)]
