"""Skrivskyddad förhandsvisning: så här ser portalen ut för en viss person.

Bara systemadministratörer. Ingen session byts och rutterna tar bara GET.
Sidornas formulär är avstängda, eftersom deras mottagare räknar på den inloggade.
"""
import logging

from odoo import http
from odoo.http import request

from .portal import FoodPortal

_logger = logging.getLogger(__name__)

ADMIN_GROUP = 'base.group_system'


def preview_partner(partner_id):
    """Personen som förhandsvisas, eller en tom post om det inte är tillåtet."""
    empty = request.env['res.partner'].sudo()
    if not request.env.user.has_group(ADMIN_GROUP):
        return empty
    partner = empty.browse(partner_id).exists()
    if partner:
        _logger.info('clio_food: uid=%s förhandsvisar portalen för partner=%s',
                     request.env.uid, partner.id)
    return partner


def preview_values(partner, values):
    return dict(values, preview=partner, preview_base=f'/my/preview/{partner.id}')


class FoodPortalPreview(FoodPortal):

    @http.route('/my/preview/<int:partner_id>/food', type='http', auth='user', website=True,
                methods=['GET'])
    def preview_food(self, partner_id, **kw):
        partner = preview_partner(partner_id)
        if not partner:
            return request.not_found()
        return request.render('clio_food.portal_food',
                              preview_values(partner, self._food_values(partner)))
