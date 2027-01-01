"""Guiden i clio_food slutar i receptbetygen för den som har receptportalen."""
from odoo.http import request

from odoo.addons.clio_food.controllers.portal_start import FoodStartPortal

from .portal import PORTAL_GROUP


class RecipeFoodStart(FoodStartPortal):

    def _start_done(self):
        if request.env.user.has_group(PORTAL_GROUP):
            return '/my/recipes/rate', 'sätt betyg på recept'
        return super()._start_done()
