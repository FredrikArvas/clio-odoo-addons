""""Var möts vi?" — Venndiagram över två personers smak.

Den inloggade är alltid ena parten. Den andra väljs med ?with= och släpps bara
igenom om personen finns i den inloggades smakgrupper.
"""
import json

from odoo import http
from odoo.addons.clio_reco_web.models.reco_venn import DEFAULT_MEDIA, MEDIA
from odoo.http import request


class RecoVennPortal(http.Controller):

    @http.route('/my/reco/meet', type='http', auth='user', website=True, methods=['GET'])
    def meet_page(self, media=DEFAULT_MEDIA, **kw):
        media = media if media in MEDIA else DEFAULT_MEDIA
        venn = request.env['clio.reco.venn']
        partners = venn._partners(request.env.user)
        wanted = kw.get('with')
        other = partners.filtered(lambda u: str(u.id) == wanted) or partners[:1]
        data = venn._data(request.env.user, other, media) if other else None
        return request.render('clio_reco_web.portal_venn', {
            'page_name': 'reco',
            'media': media,
            'partners': partners,
            'other_id': other.id,
            'data': data,
            'data_json': json.dumps(data, ensure_ascii=False) if data else '',
        })
