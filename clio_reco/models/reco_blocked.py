"""Titlar som raderats och inte ska komma tillbaka vid nästa import."""
from odoo import api, fields, models
from odoo.exceptions import AccessError

from ..lib import matching


class RecoBlocked(models.Model):
    _name = 'clio.reco.blocked'
    _description = 'Spärrad titel'
    _order = 'name'

    name = fields.Char(string='Titel', required=True)
    title_key = fields.Char(compute='_compute_title_key', store=True, index=True)
    work_type_id = fields.Many2one('clio.media.work.type', string='Verkstyp', required=True,
                                   ondelete='cascade')
    reason = fields.Char(string='Orsak')

    @api.depends('name')
    def _compute_title_key(self):
        for rec in self:
            rec.title_key = matching.title_keys(rec.name or '')[0]

    @api.model
    def _keys(self, work_type):
        return set(self.sudo().search([('work_type_id', '=', work_type.id)]).mapped('title_key'))


class ClioMediaWorkBlock(models.Model):
    _inherit = 'clio.media.work'

    def action_reco_block(self):
        if not self.env.user.has_group('clio_reco.group_clio_reco_manager'):
            raise AccessError('Bara administratörer för rekommendationer får radera och spärra.')
        self._reco_block('Vald för hand')
        return {'type': 'ir.actions.act_window_close'}

    def _reco_block(self, reason):
        """Radera verken (med tittningar och betyg) och kom ihåg titlarna."""
        blocked = self.env['clio.reco.blocked'].sudo()
        for work in self.sudo():
            if matching.title_keys(work.name)[0] not in blocked._keys(work.work_type_id):
                blocked.create({'name': work.name, 'work_type_id': work.work_type_id.id,
                                'reason': reason})
        self.sudo().unlink()
