from odoo import models
from odoo.exceptions import AccessError

# Längre än vanliga inloggningslänkar: den bjudna har inte bett om mejlet.
INVITE_HOURS = 72


class ResPartner(models.Model):
    _inherit = 'res.partner'

    def action_reco_invite(self):
        """Skapa portalkontot vid behov och mejla en inloggningslänk till Mediarådgivaren."""
        self.ensure_one()
        if not self.env.user.has_group('base.group_system'):
            raise AccessError('Bara systemadministratörer får bjuda in.')
        user = self._invite_portal_user()
        user._send_magic_link(
            self.env.ref('clio_reco_web.email_template_reco_invite'),
            INVITE_HOURS, '/my/reco')
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success',
                       'message': f'Inbjudan skickad till {user.login}.'},
        }
