"""Logg över vem som har hämtat när. Underlag också för anropsbegränsningen."""
from datetime import timedelta

from odoo import api, fields, models

MAX_FETCHES_PER_HOUR = 300
LOG_DAYS = 90


class ClioRecoFederationFetch(models.Model):
    _name = 'clio.reco.federation.fetch'
    _description = 'Federation: hämtning'
    _order = 'create_date desc, id desc'

    peer_id = fields.Many2one(
        'clio.reco.federation.peer', string='Mottagare', required=True, ondelete='cascade',
        index=True)
    since = fields.Integer(string='Från nummer', aggregator=None)
    change_count = fields.Integer(string='Antal ändringar')

    @api.model
    def _is_over_limit(self, peer):
        hour_ago = fields.Datetime.now() - timedelta(hours=1)
        count = self.sudo().search_count(
            [('peer_id', '=', peer.id), ('create_date', '>=', hour_ago)])
        return count >= MAX_FETCHES_PER_HOUR

    @api.autovacuum
    def _gc_fetches(self):
        limit = fields.Datetime.now() - timedelta(days=LOG_DAYS)
        self.sudo().search([('create_date', '<', limit)]).unlink()
