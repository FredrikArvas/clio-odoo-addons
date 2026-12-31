import hashlib
import re
import secrets
import uuid

from odoo import fields, models
from odoo.exceptions import UserError

KEY_BYTES = 16
# Höj när texten om vad som delas ändras: då gäller inget tidigare ja.
CONSENT_TEXT_VERSION = '1'
KEY_PATTERN = re.compile(r'[0-9a-f]{32}')


def person_uid(key):
    """Id:t som skickas till andra databaser. Koden går inte att räkna ut ur id:t."""
    return str(uuid.UUID(bytes=hashlib.sha256(bytes.fromhex(key)).digest()[:16]))


class ResUsers(models.Model):
    _inherit = 'res.users'

    reco_federation_key = fields.Char(
        string='Federationskod', copy=False, groups='base.group_system',
        help='Hemlig. Den som har koden kan koppla ett annat konto till samma person-id.')
    reco_federation_uid = fields.Char(
        string='Person-id (federation)', copy=False, readonly=True, groups='base.group_system',
        help='Slumpat id som följer betygen till andra databaser.')

    reco_federation_is_sharing = fields.Boolean(
        string='Delar betyg med andra Rådgivare', copy=False, readonly=True,
        groups='base.group_system')
    reco_federation_consent_date = fields.Datetime(
        string='Delningsvalet gjort', copy=False, readonly=True, groups='base.group_system')
    reco_federation_text_version = fields.Char(
        string='Textversion för delningsvalet', copy=False, readonly=True,
        groups='base.group_system')
    reco_federation_peer_ids = fields.Many2many(
        'clio.reco.federation.peer', 'clio_reco_federation_consent_rel', 'user_id', 'peer_id',
        string='Godkända mottagare', copy=False, readonly=True, groups='base.group_system')

    _unique_reco_federation_uid = models.Constraint(
        'UNIQUE(reco_federation_uid)',
        'Koden är redan kopplad till ett annat konto i den här databasen.',
    )

    def _reco_federation_set_key(self, key):
        self.sudo().write({'reco_federation_key': key, 'reco_federation_uid': person_uid(key)})

    def _reco_federation_ensure_uid(self):
        """Personens id; skapas första gången (när personen säger ja till delning)."""
        self.ensure_one()
        if not self.sudo().reco_federation_key:
            self._reco_federation_set_key(secrets.token_hex(KEY_BYTES))
        return self.sudo().reco_federation_uid

    def _reco_federation_code(self):
        """Koden att klistra in i den andra databasen, i grupper om fyra."""
        self._reco_federation_ensure_uid()
        key = self.sudo().reco_federation_key
        return '-'.join(key[start:start + 4] for start in range(0, len(key), 4))

    def _reco_federation_link(self, code):
        """Ger det här kontot samma person-id som kontot koden kommer från."""
        self.ensure_one()
        key = re.sub(r'[\s\-]', '', code or '').lower()
        if not KEY_PATTERN.fullmatch(key):
            raise UserError(self.env._('Koden ska vara 32 tecken, siffror och a–f.'))
        taken = self.sudo().with_context(active_test=False).search_count(
            [('reco_federation_uid', '=', person_uid(key)), ('id', '!=', self.id)])
        if taken:
            raise UserError(self.env._(
                'Koden är redan kopplad till ett annat konto i den här databasen.'))
        self._reco_federation_set_key(key)
        return self.sudo().reco_federation_uid

    def _reco_federation_set_sharing(self, is_sharing, peers=None):
        """Personens ja eller nej. Ett ja gäller de mottagare som visades, inga senare."""
        self.ensure_one()
        if is_sharing:
            self._reco_federation_ensure_uid()
        approved = peers if is_sharing and peers else self.env['clio.reco.federation.peer']
        before = self._reco_federation_recipients()
        self.sudo().write({
            'reco_federation_is_sharing': bool(is_sharing),
            'reco_federation_consent_date': fields.Datetime.now(),
            'reco_federation_text_version': CONSENT_TEXT_VERSION,
            'reco_federation_peer_ids': [(6, 0, approved.ids)],
        })
        if before - self._reco_federation_recipients():
            self._reco_federation_publish_soon()

    def _reco_federation_publish_soon(self):
        """Ett återtaget ja väntar inte till den dagliga körningen."""
        cron = self.env.ref('clio_reco_federation.ir_cron_publish', raise_if_not_found=False)
        if cron:
            cron.sudo()._trigger()

    def _reco_federation_recipients(self):
        """Mottagare som får personens betyg just nu. Tom = inget skickas."""
        self.ensure_one()
        user = self.sudo()
        is_allowed = (user.active and user.reco_federation_is_sharing
                      and user.reco_federation_text_version == CONSENT_TEXT_VERSION
                      and not user.reco_is_opted_out and not user.reco_is_machine)
        if not is_allowed:
            return self.env['clio.reco.federation.peer'].sudo()
        return user.reco_federation_peer_ids.filtered('active')
