from urllib.parse import quote

from odoo import api, models
from odoo.exceptions import UserError


class ResUsers(models.Model):
    _inherit = 'res.users'

    def _magic_link_url(self, hours, redirect=''):
        """En inloggningslänk som gäller i ``hours`` timmar, till första inloggningen."""
        self.ensure_one()
        partner = self.partner_id.sudo()
        partner.signup_prepare(signup_type='magic')
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url', '')
        url = '%s/web/magic_login/verify?token=%s' % (
            base_url, partner._generate_signup_token(expiration=hours))
        if redirect:
            url += '&redirect=%s' % quote(redirect)
        return url

    @api.private
    def _send_magic_link(self, template, hours, redirect=''):
        """Mejla länken. Misslyckas utskicket kastas ett fel, så att inget verkar skickat."""
        self.ensure_one()
        if not self.share:
            raise UserError('Interna användare loggar in med lösenord.')
        company = self.sudo().company_id
        email_from = company.email or self.env['ir.config_parameter'].sudo().get_param(
            'mail.default.from', '')
        template.sudo().with_context(verify_url=self._magic_link_url(hours, redirect)).send_mail(
            self.id, force_send=True, raise_exception=True,
            email_values={'email_from': email_from} if email_from else {})
