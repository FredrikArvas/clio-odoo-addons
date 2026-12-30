from odoo import models
from odoo.exceptions import AccessError

# Längre än vanliga inloggningslänkar: den bjudna har inte bett om mejlet.
INVITE_HOURS = 72


class ResPartner(models.Model):
    _inherit = 'res.partner'

    def action_food_invite(self):
        """Skapa portalkontot med receptbehörighet och mejla en inloggningslänk.

        Har personen redan ett portalkonto får det behörigheten och en ny länk.
        """
        self.ensure_one()
        if not self.env.user.has_group('base.group_system'):
            raise AccessError('Bara systemadministratörer får bjuda in.')
        user = self._invite_portal_user(
            self.env.ref('clio_food_recipe.group_clio_food_recipe_portal'))
        user._send_magic_link(
            self.env.ref('clio_food_recipe.email_template_food_invite'),
            INVITE_HOURS, '/my/food')
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success',
                       'message': f'Inbjudan skickad till {user.login}.'},
        }
