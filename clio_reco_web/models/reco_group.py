import secrets

from odoo import fields, models

MANAGER_GROUP = 'clio_reco.group_clio_reco_manager'


class RecoGroup(models.Model):
    _inherit = 'clio.reco.group'

    host_ids = fields.Many2many(
        'res.users', 'clio_reco_group_host_rel', 'group_id', 'user_id', string='Värdar',
        help='Får bjuda in, godkänna och ta bort medlemmar i portalen.')
    # Väntande ligger utanför member_ids: de får inte räknas i förslagen förrän
    # en värd har godkänt dem.
    pending_ids = fields.Many2many(
        'res.users', 'clio_reco_group_pending_rel', 'group_id', 'user_id',
        string='Vill gå med')
    invite_token = fields.Char(copy=False, index=True, groups=MANAGER_GROUP)

    def _get_invite_token(self):
        """Nyckeln i gruppens inbjudningslänk. Skapas vid behov."""
        self.ensure_one()
        if not self.invite_token:
            self.invite_token = secrets.token_urlsafe(16)
        return self.invite_token
