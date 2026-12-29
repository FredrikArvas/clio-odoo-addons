from odoo import Command, models
from odoo.exceptions import AccessError, UserError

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
        user = self._food_portal_user()
        user._send_magic_link(
            self.env.ref('clio_food_recipe.email_template_food_invite'),
            INVITE_HOURS, '/my/food')
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success',
                       'message': f'Inbjudan skickad till {user.login}.'},
        }

    def _food_portal_user(self):
        user = self.with_context(active_test=False).user_ids[:1]
        recipes = self.env.ref('clio_food_recipe.group_clio_food_recipe_portal')
        if not user:
            if not self.email:
                raise UserError('Skriv in en e-postadress på kortet först.')
            return self.env['res.users']._create_portal_user(
                self.email, groups=recipes, partner=self)
        if not user.active:
            raise UserError('Personens konto är avstängt. Aktivera det under Användare.')
        if not user.share:
            raise UserError('Personen har redan ett internt konto.')
        user.write({'group_ids': [Command.link(recipes.id)]})
        return user
