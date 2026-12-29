"""Gemensam kod för inbjudningar: portalkonto, inloggningslänk och utskick.

Vem som får bjuda in, och vilka behörigheter som delas ut, avgör anroparen. Här
ligger det som gäller alla vägar: adressen ska vara giltig och ledig, kontot blir
aldrig internt och ett misslyckat utskick syns som ett fel.
"""
from urllib.parse import quote

from odoo import Command, api, models
from odoo.exceptions import UserError
from odoo.tools import email_normalize


class ResUsers(models.Model):
    _inherit = 'res.users'

    @api.model
    def _find_by_login(self, email):
        """Kontot med den adressen, även avstängt, oavsett skiftläge."""
        exact = email.replace('\\', '\\\\').replace('_', '\\_').replace('%', '\\%')
        return self.sudo().with_context(active_test=False).search(
            [('login', '=ilike', exact)], limit=1)

    @api.model
    @api.private
    def _create_portal_user(self, email, groups=None, partner=None, name=None):
        """Nytt portalkonto på ett befintligt kort (``partner``) eller ett nytt (``name``).

        ``groups`` är tillägg utöver portalgruppen.
        """
        login = email_normalize(email or '')
        if not login:
            raise UserError('Skriv in en giltig e-postadress.')
        if self._find_by_login(login):
            raise UserError('Adressen används redan av ett annat konto.')
        wanted = self.env.ref('base.group_portal') | (groups or self.env['res.groups'])
        if self.env.ref('base.group_user') in (wanted | wanted.sudo().all_implied_ids):
            raise UserError('En inbjudan kan aldrig ge ett internt konto.')
        values = {'login': login, 'group_ids': [Command.set(wanted.ids)]}
        if partner:
            values['partner_id'] = partner.id
        else:
            values.update(name=name, email=login)
        return self.sudo().with_context(no_reset_password=True).create(values)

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
        """Mejla inloggningslänken till ett portalkonto."""
        self.ensure_one()
        if not self.share:
            raise UserError('Interna användare loggar in med lösenord.')
        self._send_access_mail(
            template, self.id, {'verify_url': self._magic_link_url(hours, redirect)},
            company=self.sudo().company_id)

    @api.model
    @api.private
    def _send_access_mail(self, template, res_id, context, email_to=None, company=None):
        """Skicka direkt. Misslyckas utskicket kastas ett fel, så att inget verkar skickat."""
        company = (company or self.env.company).sudo()
        email_from = company.email or self.env['ir.config_parameter'].sudo().get_param(
            'mail.default.from', '')
        values = {'email_from': email_from} if email_from else {}
        if email_to:
            values['email_to'] = email_to
        template.sudo().with_context(**context).send_mail(
            res_id, force_send=True, raise_exception=True, email_values=values)
