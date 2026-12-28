from odoo import api, fields, models
from odoo.exceptions import AccessError

from .clio_food_circle import MANAGER_GROUP

FOOD_GROUP = 'clio_food.group_clio_food_user'


class ResPartner(models.Model):
    _inherit = 'res.partner'

    food_preference_ids = fields.One2many(
        'clio.food.preference', 'partner_id', string='Matpreferenser', groups=FOOD_GROUP)
    food_confirmed_date = fields.Date(
        string='Matuppgifter bekräftade', groups=FOOD_GROUP, copy=False,
        help='Tomt betyder att vi inte vet, inte att personen saknar allergier.')
    food_membership_ids = fields.One2many(
        'clio.food.membership', 'partner_id', string='Sällskap', groups=FOOD_GROUP)
    food_is_visible = fields.Boolean(
        compute='_compute_food_is_visible', compute_sudo=False, groups=FOOD_GROUP,
        help='Ser jag personens hela matlista?')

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
