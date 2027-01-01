"""Sidan där upphovspersonen svarar. Ingen inloggning: länken är nyckeln.

Att öppna länken ändrar ingenting, så att ett mejlfilter inte kan svara åt någon.
"""
from odoo import http
from odoo.http import request

from ..lib.ingredients import without_comments
from ..models.res_partner_author import CONSENT_TEXT

ANSWERS = {'yes': 'approved', 'no': 'declined'}


class RecipeConsent(http.Controller):

    @http.route('/recipe-consent/<string:token>', type='http', auth='public', website=True,
                methods=['GET'], sitemap=False)
    def consent_page(self, token, saved='', **kw):
        author = self._author(token)
        if not author:
            return request.not_found()
        response = request.render('clio_food_recipe.portal_consent', {
            'author': author, 'recipes': author.authored_recipe_ids.filtered('active'), 'token': token,
            'saved': bool(saved), 'consent_text': CONSENT_TEXT,
            'lines': without_comments,
        })
        return self._private(response)

    @http.route('/recipe-consent/<string:token>', type='http', auth='public', website=True,
                methods=['POST'], sitemap=False)
    def consent_save(self, token, **post):
        author = self._author(token)
        if not author:
            return request.not_found()
        for recipe in author.authored_recipe_ids.filtered('active'):
            state = ANSWERS.get(post.get(f'answer_{recipe.id}'))
            if state:
                recipe._record_consent(state)
        return request.redirect(f'/recipe-consent/{token}?saved=1')

    @http.route('/recipe-consent/<string:token>/image/<int:recipe_id>', type='http',
                auth='public', website=True, methods=['GET'], sitemap=False)
    def consent_image(self, token, recipe_id, **kw):
        author = self._author(token)
        recipe = author.authored_recipe_ids.filtered(
            lambda r: r.id == recipe_id and r.active) if author else None
        if not recipe or not recipe.image_1024:
            return request.not_found()
        stream = request.env['ir.binary']._get_image_stream_from(recipe, 'image_1024')
        return self._private(stream.get_response())

    def _author(self, token):
        return request.env['res.partner'].sudo().search(
            [('recipe_consent_token', '=', token)], limit=1) if token else None

    def _private(self, response):
        response.headers['Cache-Control'] = 'private, no-store'
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['X-Robots-Tag'] = 'noindex'
        return response
