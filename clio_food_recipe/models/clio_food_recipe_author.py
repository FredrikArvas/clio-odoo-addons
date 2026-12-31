"""Upphovspersoner och länken där de själva godkänner att deras recept visas.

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


class ClioFoodRecipeAuthor(models.Model):
    _name = 'clio.food.recipe.author'
    _description = 'Upphovsperson till recept'
    _inherit = ['mail.thread']
    _order = 'name'

    name = fields.Char(string='Namn', required=True, tracking=True)
    email = fields.Char(string='E-post', required=True, tracking=True)
    # Bara administratörer får läsa länkens hemlighet.
    token = fields.Char(copy=False, groups='base.group_system')
    link_sent_date = fields.Datetime(string='Länk skickad', readonly=True, copy=False)
    recipe_ids = fields.One2many(
        'clio.food.recipe', 'author_id', string='Recept', readonly=True)
    recipe_count = fields.Integer(string='Antal recept', compute='_compute_counts', store=True)
    approved_count = fields.Integer(string='Godkända', compute='_compute_counts', store=True)

    @api.depends('recipe_ids.consent_state', 'recipe_ids.active')
    def _compute_counts(self):
        for author in self:
            author.recipe_count = len(author.recipe_ids)
            author.approved_count = len(
                author.recipe_ids.filtered(lambda r: r.consent_state == 'approved'))

    def write(self, vals):
        if 'email' in vals:
            new = email_normalize(vals['email'] or '')
            changed = self.filtered(lambda a: email_normalize(a.email or '') != new)
            # En gammal länk gick till en annan adress, och det gjorde svaren också.
            changed.sudo().write({'token': False, 'link_sent_date': False})
            # Ett nej står kvar: det ska inte gå att häva genom att byta adress.
            approved = changed.sudo().recipe_ids.filtered(lambda r: r.consent_state == 'approved')
            approved.write(dict(NO_CONSENT))
        return super().write(vals)

    def action_send_link(self):
        self.ensure_one()
        self.check_access('write')
        address = email_normalize(self.email or '')
        if not address:
            raise UserError('E-postadressen går inte att använda.')
        own = {email_normalize(self.env.user.email or ''), email_normalize(self.env.user.login)}
        if address in own:
            raise UserError(
                'Adressen är din egen. Är recepten dina väljer du "Mitt eget" på dem.')
        if not self.recipe_ids:
            raise UserError('Koppla minst ett recept till personen först.')
        record = self.sudo()
        if not record.token:
            record.token = secrets.token_urlsafe(32)
        self._send_mail(address, f'{self.get_base_url()}/recipe-consent/{record.token}')
        record.link_sent_date = fields.Datetime.now()
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success', 'message': f'Länken skickad till {address}.'},
        }

    def action_revoke_link(self):
        """Den gamla länken slutar gälla. Lämnade svar ligger kvar."""
        self.check_access('write')
        self.sudo().write({'token': False, 'link_sent_date': False})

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
