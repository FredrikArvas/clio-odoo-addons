from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from .clio_food_circle import MANAGER_GROUP
from .clio_food_preference import CONSENT_MISSING, CONSENT_VERSION, HEALTH_LEVELS

FOOD_GROUP = 'clio_food.group_clio_food_user'
CONSENT_FIELDS = {'food_consent_date', 'food_consent_version'}


class ResPartner(models.Model):
    _inherit = 'res.partner'

    food_preference_ids = fields.One2many(
        'clio.food.preference', 'partner_id', string='Matpreferenser', groups=FOOD_GROUP)
    food_confirmed_date = fields.Date(
        string='Matuppgifter bekräftade', groups=FOOD_GROUP, copy=False,
        help='Tomt betyder att vi inte vet, inte att personen saknar allergier.')
    food_consent_date = fields.Datetime(
        string='Samtycke till hälsouppgifter', groups=FOOD_GROUP, copy=False, readonly=True)
    food_consent_version = fields.Char(
        string='Samtyckestextens version', groups=FOOD_GROUP, copy=False, readonly=True)
    food_start_date = fields.Date(
        string='Guiden genomförd', groups=FOOD_GROUP, copy=False, readonly=True)
    food_membership_ids = fields.One2many(
        'clio.food.membership', 'partner_id', string='Sällskap', groups=FOOD_GROUP)
    food_is_visible = fields.Boolean(
        compute='_compute_food_is_visible', compute_sudo=False, groups=FOOD_GROUP,
        help='Ser jag personens hela matlista?')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._guard_consent_fields(vals)
        return super().create(vals_list)

    def write(self, vals):
        self._guard_consent_fields(vals)
        return super().write(vals)

    def _guard_consent_fields(self, vals):
        """Samtycket är personens eget och sätts aldrig direkt av någon annan."""
        if not self.env.su and any(vals.get(name) for name in CONSENT_FIELDS):
            raise AccessError('Samtycket kan bara lämnas av personen själv.')

    def _food_give_consent(self):
        """Anropas bara av portalen, för den inloggades egen kontakt (sudo)."""
        self.ensure_one()
        self.write({'food_consent_date': fields.Datetime.now(),
                    'food_consent_version': CONSENT_VERSION})

    def _food_withdraw_consent(self):
        """Ta bort hälsouppgifterna. Listan räknas sedan som okänd, inte som fri."""
        self.ensure_one()
        self.food_preference_ids.filtered(lambda p: p.level in HEALTH_LEVELS).unlink()
        self.write({'food_consent_date': False, 'food_consent_version': False,
                    'food_confirmed_date': False})

    @api.depends_context('uid')
    def _compute_food_is_visible(self):
        visible = self._food_visible_among()
        for rec in self:
            rec.food_is_visible = rec in visible or not rec.id

    def _food_visible_among(self):
        """De kontakter vars hela matlista den inloggade får se."""
        if self.env.su or self.env.user.has_group(MANAGER_GROUP):
            return self
        me = self.env.user.partner_id
        shared = self.env['clio.food.membership'].sudo().search(
            [('partner_id', 'in', self.ids), ('is_shared', '=', True)])
        viewable = shared.filtered(lambda m: m.circle_id._can_view_lists(me))
        return self.filtered(lambda p: p == me or p in viewable.partner_id)

    def action_food_portal_preview(self):
        """Öppna portalen som den här personen ser den, skrivskyddad."""
        self.ensure_one()
        if not self.env.user.has_group('base.group_system'):
            raise AccessError('Bara systemadministratörer får förhandsvisa portalen.')
        return {'type': 'ir.actions.act_url', 'target': 'new',
                'url': f'/my/preview/{self.id}/food'}

    def action_food_guide(self):
        """Registrera preferenser nivå för nivå."""
        self.ensure_one()
        return self.env['clio.food.guide']._open(self)

    def action_food_confirm(self):
        self._check_food_visible()
        if not self.env.su and self.sudo().filtered(lambda p: not p.food_consent_date):
            raise UserError(CONSENT_MISSING)
        self.write({'food_confirmed_date': fields.Date.context_today(self)})

    def action_food_clear(self):
        """Ta bort alla matuppgifter om personen, inklusive historik."""
        self._check_food_visible()
        self.food_preference_ids.unlink()
        self.write({'food_confirmed_date': False})

    def _check_food_visible(self):
        """Man får inte bekräfta eller tömma en lista man inte ser hela."""
        if self - self._food_visible_among():
            raise AccessError('Du ser inte personens hela matlista.')
