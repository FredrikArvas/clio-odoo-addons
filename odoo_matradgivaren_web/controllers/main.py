"""Den som inte gjort guiden kommer dit först.

Bara startsidan /my styrs om. Dit leder både inloggningen och inloggningslänken,
och övriga sidor går att nå direkt.
"""
from odoo import http
from odoo.addons.portal.controllers.portal import CustomerPortal
from odoo.http import request

SKIP_KEY = 'food_start_skipped'


class StartFirstPortal(CustomerPortal):

    @http.route()
    def home(self, **kw):
        if kw.pop('skip_start', None):
            request.session[SKIP_KEY] = True
        elif self._needs_start():
            return request.redirect('/my/food/start')
        return super().home(**kw)

    def _needs_start(self):
        """Portalkonto utan genomförd guide och utan något i matlistan."""
        if not request.env.user.share or request.session.get(SKIP_KEY):
            return False
        partner = request.env.user.partner_id.sudo()
        return not (partner.food_start_date or partner.food_confirmed_date
                    or partner.food_preference_ids)
