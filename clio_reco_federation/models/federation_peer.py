import hashlib
import re
import secrets

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

API_KEY_BYTES = 32
# Bara värdnamn och eventuell port: inga användaruppgifter, sökvägar eller parametrar.
URL_PATTERN = re.compile(r'https://[A-Za-z0-9.\-]+(:[0-9]{1,5})?/?')


def _hash_key(key):
    return hashlib.sha256(key.encode()).hexdigest()


class ClioRecoFederationPeer(models.Model):
    _name = 'clio.reco.federation.peer'
    _description = 'Federation: annan Rådgivare'
    _inherit = ['mail.thread']
    _order = 'name'

    name = fields.Char(string='Namn', required=True, tracking=True)
    operator = fields.Char(
        string='Ansvarig', required=True, tracking=True,
        help='Vem som ansvarar för det databasen tar emot. Visas för den som väljer att dela.')
    active = fields.Boolean(default=True, tracking=True)

    api_key_hash = fields.Char(copy=False, readonly=True, groups='base.group_system')
    has_api_key = fields.Boolean(
        string='Har nyckel', compute='_compute_has_api_key', compute_sudo=True)
    publish_sequence = fields.Integer(string='Senaste löpnummer', copy=False, readonly=True)

    # Hämtning: fylls i om vi ska få betyg från mottagaren.
    url = fields.Char(
        string='Adress', copy=False, tracking=True, groups='base.group_system',
        help='Den andra databasens adress, till exempel https://namn.exempel.se')
    remote_api_key = fields.Char(
        string='Nyckel för hämtning', copy=False, groups='base.group_system',
        help='Nyckeln den andra parten har skapat åt oss.')
    remote_database_uid = fields.Char(
        string='Källans databas-id', copy=False, readonly=True, groups='base.group_system')
    epoch = fields.Char(
        string='Källans epok', copy=False, readonly=True, groups='base.group_system')
    last_number = fields.Integer(string='Hämtat till nummer', copy=False, readonly=True)
    last_contact = fields.Datetime(string='Senaste kontakt', copy=False, readonly=True)
    last_fetch_error = fields.Char(string='Senaste fel', copy=False, readonly=True)

    # Avslut: en arkiverad part får fortsätta hämta tills den har fått alla raderingar.
    deletions_fetched_date = fields.Datetime(
        string='Raderingarna hämtade', copy=False, readonly=True,
        help='När den arkiverade parten hade hämtat alla raderingar av det vi skickat.')

    @api.constrains('url')
    def _check_url(self):
        for peer in self.sudo():
            if peer.url and not URL_PATTERN.fullmatch(peer.url):
                raise ValidationError(self.env._(
                    'Adressen ska vara https:// följt av värdnamnet, inget mer.'))

    def write(self, values):
        # Arkiverad källa eller ny adress: det som hämtats därifrån raderas.
        forget = self.browse()
        if 'active' in values and not values['active']:
            forget = self
        elif 'url' in values:
            forget = self.sudo().filtered(lambda peer: peer.url != values['url']).sudo(False)
        result = super().write(values)
        forget._forget_remote()
        if 'active' in values:
            if values['active']:
                super(ClioRecoFederationPeer, self.sudo()).write({'deletions_fetched_date': False})
            else:
                self._end_sharing()
        return result

    def _end_sharing(self):
        """Ja:et till en avslutad part upphör, och raderingarna görs klara direkt."""
        users = self.env['res.users'].sudo().with_context(active_test=False)
        users.search([('reco_federation_peer_ids', 'in', self.ids)]).write(
            {'reco_federation_peer_ids': [(3, peer_id) for peer_id in self.ids]})
        users._reco_federation_publish_soon()

    def _note_fetch(self, since):
        """`since` är det parten redan har sparat: har en avslutad part fått allt?"""
        self.ensure_one()
        peer = self.sudo()
        if peer.active or peer.deletions_fetched_date or since < peer.publish_sequence:
            return
        has_rows_left = self.env['clio.reco.federation.publication'].sudo().search_count(
            [('peer_id', '=', peer.id), ('is_deleted', '=', False)], limit=1)
        if not has_rows_left:
            peer.deletions_fetched_date = fields.Datetime.now()
            peer.message_post(body=self.env._('Parten har hämtat alla raderingar.'))

    def _forget_remote(self):
        """Raderar allt hämtat från källan; nästa hämtning börjar från början."""
        if not self:
            return
        domain = [('peer_id', 'in', self.ids)]
        self.env['clio.reco.federation.remote.rating'].sudo().search(domain).unlink()
        self.env['clio.reco.federation.remote.person'].sudo().search(domain).unlink()
        super(ClioRecoFederationPeer, self.sudo()).write({
            'last_number': 0, 'last_contact': False, 'epoch': False,
            'remote_database_uid': False})

    def action_fetch_now(self):
        self._check_system_user()
        for peer in self.sudo():
            self.env['clio.reco.federation.harvest']._harvest_peer(peer)

    @api.depends('api_key_hash')
    def _compute_has_api_key(self):
        for peer in self:
            peer.has_api_key = bool(peer.api_key_hash)

    def _check_system_user(self):
        if not self.env.su and not self.env.user.has_group('base.group_system'):
            raise AccessError(self.env._('Bara administratören får göra det här.'))

    def _new_api_key(self):
        """Ny nyckel; den förra slutar gälla. Bara hashen sparas."""
        self.ensure_one()
        key = secrets.token_urlsafe(API_KEY_BYTES)
        self.sudo().api_key_hash = _hash_key(key)
        self.sudo().message_post(body=self.env._('Ny hämtningsnyckel skapad.'))
        return key

    @api.model
    def _find_by_key(self, key):
        """Parten nyckeln hör till, annars tom. Även arkiverade: de ska få raderingarna."""
        peers = self.sudo().with_context(active_test=False)
        if not key:
            return peers.browse()
        return peers.search([('api_key_hash', '=', _hash_key(key))], limit=1)

    def action_create_api_key(self):
        self._check_system_user()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Ny hämtningsnyckel'),
            'res_model': 'clio.reco.federation.key',
            'view_mode': 'form',
            'target': 'new',
            # Nyckeln visas en gång och sparas inte: rutan stängs utan att posten skapas.
            'context': {'default_key': self._new_api_key()},
        }

    def action_revoke_api_key(self):
        self._check_system_user()
        for peer in self.sudo():
            peer.api_key_hash = False
            peer.message_post(body=self.env._('Hämtningsnyckeln spärrad.'))

    def action_new_epoch(self):
        """Efter återställning från säkerhetskopia: mottagarna laddar om allt."""
        self._check_system_user()
        self.env['clio.reco.federation.identity']._new_epoch()
