"""En diskussionskanal per sällskap, bara för medlemmar och värdar med konto.

Kanalen är av typen ``group`` (bara medlemmar). Sällskapet bestämmer vilka de är.
"""
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class ClioFoodCircle(models.Model):
    _inherit = 'clio.food.circle'

    discussion_channel_id = fields.Many2one(
        'discuss.channel', string='Diskussionskanal', readonly=True, copy=False,
        ondelete='set null')

    def _discussion_partners(self):
        """Värdar och godkända medlemmar som har ett inloggningskonto."""
        self.ensure_one()
        circle = self.sudo()
        approved = circle.membership_ids.filtered(lambda m: not m.is_pending).partner_id
        return (circle.host_ids | approved).filtered(
            lambda p: any(not u._is_public() for u in p.user_ids))

    def _ensure_discussion(self):
        self.ensure_one()
        circle = self.sudo()
        if not circle.discussion_channel_id:
            circle.discussion_channel_id = self.env['discuss.channel'].sudo().create(
                {'name': circle.name, 'channel_type': 'group'})
        circle._sync_discussion()
        return circle.discussion_channel_id

    def _sync_discussion(self):
        """Kanalens medlemmar ska vara exakt de som får vara med just nu."""
        for circle in self.sudo().filtered('discussion_channel_id'):
            channel = circle.discussion_channel_id
            wanted = circle._discussion_partners()
            members = self.env['discuss.channel.member'].sudo().search(
                [('channel_id', '=', channel.id)])
            members.filtered(lambda m: m.partner_id not in wanted).unlink()
            missing = wanted - members.exists().partner_id
            if missing:
                channel._add_members(partners=missing, post_joined_message=False)
            values = {'name': circle.name, 'active': circle.active}
            if any(channel[key] != value for key, value in values.items()):
                channel.write(values)

    def action_open_discussion(self):
        self.ensure_one()
        if self.env.user.partner_id not in self._discussion_partners():
            raise UserError('Bara värdar och medlemmar i sällskapet kan delta i diskussionen.')
        channel = self._ensure_discussion()
        return {'type': 'ir.actions.act_url', 'target': 'self',
                'url': f'/odoo/discuss?active_id=discuss.channel_{channel.id}'}

    def write(self, vals):
        result = super().write(vals)
        if {'host_ids', 'name', 'active'} & set(vals):
            self._sync_discussion()
        return result

    def unlink(self):
        channels = self.sudo().discussion_channel_id
        result = super().unlink()
        # Historiken arkiveras, men ingen kommer längre åt den.
        self.env['discuss.channel.member'].sudo().search(
            [('channel_id', 'in', channels.ids)]).unlink()
        channels.write({'active': False})
        return result


class ClioFoodMembership(models.Model):
    _inherit = 'clio.food.membership'

    @api.model_create_multi
    def create(self, vals_list):
        memberships = super().create(vals_list)
        memberships.circle_id._sync_discussion()
        return memberships

    def write(self, vals):
        result = super().write(vals)
        if 'is_pending' in vals:
            self.circle_id._sync_discussion()
        return result

    def unlink(self):
        circles = self.circle_id
        result = super().unlink()
        circles._sync_discussion()
        return result


class DiscussChannelMember(models.Model):
    _inherit = 'discuss.channel.member'

    @api.constrains('channel_id', 'partner_id', 'guest_id')
    def _check_food_circle_member(self):
        """Stoppar inbjudningar och gästlänkar förbi sällskapet."""
        circles = self.env['clio.food.circle'].sudo().with_context(active_test=False).search(
            [('discussion_channel_id', 'in', self.channel_id.ids)])
        for circle in circles:
            members = self.filtered(lambda m: m.channel_id == circle.discussion_channel_id)
            allowed = circle._discussion_partners()
            if any(member.partner_id not in allowed for member in members):
                raise ValidationError(
                    'Bara värdar och medlemmar med konto kan vara med i sällskapets diskussion.')
