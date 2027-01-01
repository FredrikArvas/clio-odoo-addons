import secrets

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

MANAGER_GROUP = 'clio_food.group_clio_food_manager'


class ClioFoodCircle(models.Model):
    _name = 'clio.food.circle'
    _description = 'Sällskap (jul på landet, bokklubb, klassfest)'
    _inherit = ['mail.thread']
    _order = 'name'

    name = fields.Char(string='Namn', required=True, tracking=True)
    host_ids = fields.Many2many(
        'res.partner', 'clio_food_circle_host_rel', 'circle_id', 'partner_id',
        string='Värdar', default=lambda self: self.env.user.partner_id)
    visibility = fields.Selection(
        [('hosts', 'Bara värdarna'), ('members', 'Alla medlemmar')],
        string='Vem ser delade matlistor', default='hosts', required=True, tracking=True)
    end_date = fields.Date(
        string='Slutdatum', tracking=True,
        help='Efter det datumet visas inga matlistor längre. Tomt = tills vidare.')
    membership_ids = fields.One2many('clio.food.membership', 'circle_id', string='Medlemmar')
    member_count = fields.Integer(compute='_compute_counts', string='Antal medlemmar')
    shared_count = fields.Integer(compute='_compute_counts', string='Delar matlista')
    active = fields.Boolean(default=True)
    invite_token = fields.Char(copy=False, index=True, groups=MANAGER_GROUP)
    invite_expires = fields.Date(
        string='Länken gäller till och med', copy=False,
        help='Efter det datumet går det inte att gå med via länken. Tomt = tills den stängs.')
    invite_closed = fields.Boolean(string='Länken är stängd', copy=False, tracking=True)

    invite_url = fields.Char(
        string='Inbjudningslänk', compute='_compute_invite_url', compute_sudo=True,
        groups=MANAGER_GROUP)

    @api.depends('invite_token', 'invite_closed')
    def _compute_invite_url(self):
        for rec in self:
            rec.invite_url = (
                f'{rec.get_base_url()}/my/food/join/{rec.invite_token}'
                if rec.invite_token and not rec.invite_closed else False)

    def action_open_link(self):
        """Skapar länken, eller öppnar en stängd med en ny."""
        self.ensure_one()
        if self.invite_closed:
            self.write({'invite_closed': False, 'invite_expires': False})
        self._get_invite_token()

    def action_close_link(self):
        self.ensure_one()
        self._close_link()

    def _get_invite_token(self):
        """Skapas när den behövs, så att varje sällskap får en egen."""
        self.ensure_one()
        if not self.invite_token:
            self.invite_token = secrets.token_urlsafe(16)
        return self.invite_token

    @api.depends('membership_ids.is_shared')
    def _compute_counts(self):
        for rec in self:
            rec.member_count = len(rec.membership_ids)
            rec.shared_count = len(rec.membership_ids.filtered('is_shared'))

    def write(self, vals):
        before = {rec.id: (rec.visibility, rec.host_ids) for rec in self}
        result = super().write(vals)
        for rec in self:
            visibility, hosts = before[rec.id]
            is_widened = visibility == 'hosts' and rec.visibility == 'members'
            if is_widened or rec.host_ids - hosts:
                rec._reset_sharing()
        return result

    def _reset_sharing(self):
        """Fler får se än när man sa ja: alla får ta ställning på nytt."""
        shared = self.sudo().membership_ids.filtered('is_shared')
        if shared:
            shared.write({'is_shared': False, 'shared_date': False})
            self.message_post(body='Fler kan nu se matlistorna, så all delning har stängts av.')

    def _is_open(self):
        self.ensure_one()
        today = fields.Date.context_today(self)
        return self.active and (not self.end_date or self.end_date >= today)

    def _link_is_open(self):
        """Går det att gå med via länken? Den som har den blir medlem direkt."""
        self.ensure_one()
        today = fields.Date.context_today(self)
        return (self._is_open() and not self.invite_closed
                and (not self.invite_expires or self.invite_expires >= today))

    def _close_link(self):
        """Nyckeln kastas, så att en stängd länk aldrig börjar gälla igen."""
        self.ensure_one()
        self.write({'invite_closed': True, 'invite_token': False, 'invite_expires': False})

    def _can_view_lists(self, partner):
        """Får `partner` se delade matlistor i sällskapet?"""
        self.ensure_one()
        if not self._is_open():
            return False
        if partner in self.host_ids:
            return True
        approved = self.membership_ids.filtered(lambda m: not m.is_pending).partner_id
        return self.visibility == 'members' and partner in approved


class ClioFoodMembership(models.Model):
    _name = 'clio.food.membership'
    _description = 'Medlemskap i sällskap'
    _inherit = ['mail.thread']
    _order = 'circle_id, partner_id'
    _rec_name = 'partner_id'

    circle_id = fields.Many2one(
        'clio.food.circle', string='Sällskap', required=True, index=True, ondelete='cascade')
    partner_id = fields.Many2one(
        'res.partner', string='Person', required=True, index=True, ondelete='cascade')
    is_shared = fields.Boolean(
        string='Delar namn och matlista', tracking=True,
        help='Bara personen själv eller en Mat-administratör kan slå på det.')
    shared_date = fields.Date(string='Delar sedan', readonly=True, copy=False)
    is_pending = fields.Boolean(
        string='Väntar på godkännande', tracking=True,
        help='Väntar på att en värd godkänner. Den som går med via länken är medlem direkt.')

    _circle_partner_uniq = models.Constraint(
        'UNIQUE(circle_id, partner_id)', 'Personen är redan med i sällskapet.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('is_shared'):
                self._check_may_share(self.env['res.partner'].browse(vals.get('partner_id')))
                vals['shared_date'] = fields.Date.context_today(self)
        # Medlemmen ska inte bli följare bara för att raden skapas.
        return super(ClioFoodMembership, self.with_context(mail_create_nosubscribe=True)).create(
            vals_list)

    def write(self, vals):
        if any(key in vals and any(rec[key].id != vals[key] for rec in self)
               for key in ('partner_id', 'circle_id')):
            raise UserError('Ta bort raden och lägg till en ny i stället.')
        if vals.get('is_shared'):
            self._check_may_share(self.partner_id)
            vals = dict(vals, shared_date=fields.Date.context_today(self))
        return super().write(vals)

    def _check_may_share(self, partners):
        """Samtycket är personens eget."""
        if self.env.su or self.env.user.has_group(MANAGER_GROUP):
            return
        if partners != self.env.user.partner_id:
            raise AccessError('Bara personen själv kan slå på delningen.')
