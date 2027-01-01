"""Upphovspersonen är en vanlig kontakt, med en länk för att godkänna sina recept.

Länken skickas bara till upphovspersonens adress och går inte att läsa i systemet för
den som lagt upp receptet, så att ingen godkänner åt någon annan av misstag.
"""
import logging
import secrets

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import email_normalize

_logger = logging.getLogger(__name__)

# Sparas med godkännandet, så att det går att se vad personen svarade på.
CONSENT_TEXT = ('Jag har skrivit receptet eller får bestämma över det, och godkänner att '
                'det visas med bild i tjänsten.')
CONSENT_STATES = [('approved', 'Godkänt'), ('declined', 'Nej')]
NO_CONSENT = dict.fromkeys(('consent_state', 'consent_date', 'consent_email', 'consent_text'), False)


class ResPartner(models.Model):
    _inherit = 'res.partner'

    # Bara administratörer får läsa länkens hemlighet.
    recipe_consent_token = fields.Char(copy=False, groups='base.group_system')
    recipe_link_sent_date = fields.Datetime(
        string='Receptlänk skickad', readonly=True, copy=False)
    authored_recipe_ids = fields.One2many(
        'clio.food.recipe', 'author_id', string='Recept av personen', readonly=True)
    authored_recipe_count = fields.Integer(
        string='Antal recept', compute='_compute_authored_counts', store=True)
    authored_approved_count = fields.Integer(
        string='Godkända recept', compute='_compute_authored_counts', store=True)

    @api.depends('authored_recipe_ids.consent_state', 'authored_recipe_ids.active')
    def _compute_authored_counts(self):
        for partner in self:
            recipes = partner.authored_recipe_ids
            partner.authored_recipe_count = len(recipes)
            partner.authored_approved_count = len(
                recipes.filtered(lambda r: r.consent_state == 'approved'))

    def write(self, vals):
        if 'email' in vals:
            new = email_normalize(vals['email'] or '')
            # Byter personen sin egen adress gäller svaren fortfarande.
            changed = self.sudo().filtered(
                lambda p: email_normalize(p.email or '') != new
                and p != self.env.user.partner_id
                and (p.recipe_consent_token or p.authored_recipe_ids))
            # En gammal länk gick till en annan adress, och det gjorde svaren också.
            changed.write({'recipe_consent_token': False, 'recipe_link_sent_date': False})
            # Ett nej står kvar: det ska inte gå att häva genom att byta adress.
            approved = changed.authored_recipe_ids.filtered(
                lambda r: r.consent_state == 'approved')
            approved.write(dict(NO_CONSENT))
        return super().write(vals)

    def action_send_recipe_link(self):
        self.ensure_one()
        self.check_access('write')
        address = email_normalize(self.email or '')
        if not address:
            raise UserError('E-postadressen går inte att använda.')
        own = {email_normalize(self.env.user.email or ''), email_normalize(self.env.user.login)}
        if address in own:
            raise UserError(
                'Adressen är din egen. Är recepten dina väljer du "Mitt eget" på dem.')
        if not self.authored_recipe_ids:
            raise UserError('Koppla minst ett recept till personen först.')
        record = self.sudo()
        if not record.recipe_consent_token:
            record.recipe_consent_token = secrets.token_urlsafe(32)
        self._send_mail(address, f'{self.get_base_url()}/recipe-consent/{record.recipe_consent_token}')
        record.recipe_link_sent_date = fields.Datetime.now()
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success', 'message': f'Länken skickad till {address}.'},
        }

    def action_revoke_recipe_link(self):
        """Den gamla länken slutar gälla. Lämnade svar ligger kvar."""
        self.check_access('write')
        self.sudo().write({'recipe_consent_token': False, 'recipe_link_sent_date': False})

    def _send_mail(self, address, url):
        # Utan koppling till posten: brevet och länken ska inte synas i loggen.
        body = self.env['ir.qweb']._render('clio_food_recipe.mail_author_consent', {
            'author': self, 'sender': self.env.user.name,
            'company': self.env.company.name, 'url': url})
        mail = self.env['mail.mail'].sudo().create({
            'subject': f'{self.env.user.name} vill visa dina recept',
            'email_from': self.env.company.email_formatted or self.env.user.email_formatted,
            'email_to': address,
            'body_html': Markup(body),
            'auto_delete': True,
        })
        try:
            mail.send(raise_exception=True)
        except Exception as exc:
            _logger.warning('clio_food_recipe: länken kunde inte skickas: %s', type(exc).__name__)
            raise UserError('Mejlet kunde inte skickas. Kontrollera mejlinställningen.') from exc
