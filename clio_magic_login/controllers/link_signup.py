"""Gemensam kod för att gå med via en länk, även utan konto.

Kontot skapas först när adressen är bevisad: besökaren får ett mejl med en signerad
länk och bekräftar där. Svaret på formuläret är detsamma vare sig adressen har ett
konto eller inte. Vem länken gäller för, och vad den nya användaren får göra,
avgör anroparen.
"""
from odoo import fields
from odoo.http import request
from odoo.tools import email_normalize, hash_sign, verify_hash_signed

SIGNUP_HOURS = 24
LOGIN_HOURS = 0.25
NAME_MAX_LENGTH = 60
# Skydd mot att formuläret används för att skicka mängder av mejl.
MAILS_PER_DAY = 30


class LinkSignup:
    """Blandas in i en controller. Sätt de tre attributen i underklassen.

    ``res_id`` är posten man går med i (sällskap, smakgrupp), ``token`` dess
    inbjudningsnyckel och ``path`` sidan som länken leder till.
    """

    signup_scope = None
    signup_template = None
    mails_parameter = None

    @staticmethod
    def _clean_signup(name, email):
        return (' '.join((name or '').split())[:NAME_MAX_LENGTH],
                email_normalize(email or ''))

    def _may_send_mail(self):
        parameters = request.env['ir.config_parameter'].sudo()
        today = str(fields.Date.context_today(request.env.user))
        day, _sep, count = (parameters.get_param(self.mails_parameter) or '').partition(':')
        sent = int(count) if day == today and count.isdigit() else 0
        if sent >= MAILS_PER_DAY:
            return False
        parameters.set_param(self.mails_parameter, f'{today}:{sent + 1}')
        return True

    def _send_join_mail(self, record, token, path, name, email):
        """Har adressen ett konto får den en inloggningslänk, annars en bekräftelse."""
        user = request.env['res.users']._find_by_login(email)
        if user:
            # Interna och avstängda konton får ingen länk.
            if user.active and user.share:
                template = request.env.ref('clio_magic_login.email_template_magic_link')
                user._send_magic_link(template, LOGIN_HOURS, path)
            return
        key = hash_sign(request.env(su=True), self.signup_scope,
                        [record.id, token, name, email], expiration_hours=SIGNUP_HOURS)
        url = f'{record.get_base_url()}{path}/confirm?key={key}'
        request.env['res.users']._send_access_mail(
            request.env.ref(self.signup_template), record.id, {'confirm_url': url},
            email_to=email)

    def _read_signup_key(self, key, record, token):
        """(namn, adress) ur en giltig, oanvänd nyckel för posten, annars None."""
        data = verify_hash_signed(request.env(su=True), self.signup_scope, key) if key else None
        if not data or data[0] != record.id or data[1] != token:
            return None
        _res_id, _token, name, email = data
        # Finns kontot redan är länken förbrukad: den loggar aldrig in någon igen.
        if request.env['res.users']._find_by_login(email):
            return None
        return name, email

    def _log_in(self, user):
        request.session['pre_login'] = user.login
        request.session['pre_uid'] = user.id
        request.session.finalize(request.env)
        request.update_env(user=user.id)
        request.env['res.users'].browse(user.id).sudo()._update_last_login()
