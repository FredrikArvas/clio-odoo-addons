from odoo import Command, api, models
from odoo.exceptions import UserError


class ResPartner(models.Model):
    _inherit = 'res.partner'

    @api.private
    def _invite_portal_user(self, groups=None):
        """Kortets portalkonto inför en inbjudan; skapas om det saknas.

        ``groups`` är tillägg utöver portalgruppen. Vem som får bjuda in avgör anroparen.
        """
        self.ensure_one()
        groups = groups or self.env['res.groups']
        user = self.with_context(active_test=False).user_ids[:1]
        if not user:
            if not self.email:
                raise UserError('Skriv in en e-postadress på kortet först.')
            return self.env['res.users']._create_portal_user(
                self.email, groups=groups, partner=self)
        if not user.active:
            raise UserError('Personens konto är avstängt. Aktivera det under Användare.')
        if not user.share:
            raise UserError('Personen har redan ett internt konto.')
        if groups:
            user.write({'group_ids': [Command.link(group.id) for group in groups]})
        return user
