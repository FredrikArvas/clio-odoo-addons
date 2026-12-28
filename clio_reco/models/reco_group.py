from odoo import api, fields, models


class RecoGroup(models.Model):
    _name = 'clio.reco.group'
    _description = 'Smakgrupp (familj, bokklubb)'
    _inherit = ['mail.thread']
    _order = 'name'

    name = fields.Char(required=True, tracking=True)
    kind = fields.Selection(
        [('family', 'Familj'), ('bookclub', 'Bokklubb'), ('other', 'Annat')],
        default='family', required=True, string='Typ', tracking=True,
    )
    member_ids = fields.Many2many(
        'res.users',
        'clio_reco_group_member_rel',
        'group_id',
        'user_id',
        string='Medlemmar',
    )
    member_count = fields.Integer(compute='_compute_member_count', store=True, string='Antal medlemmar')
    active = fields.Boolean(default=True)
    note = fields.Text(string='Anteckning')

    @api.depends('member_ids')
    def _compute_member_count(self):
        for rec in self:
            rec.member_count = len(rec.member_ids)

    @api.model
    def _comparable_users(self, users):
        """Användare som får jämföras med någon av `users`.

        Gruppkamrater i aktiva grupper plus personer som gett samtycke på
        minst ett betyg. Maskinkonton och de som valt att inte delta tas
        alltid bort.
        """
        groups = self.sudo().search([('member_ids', 'in', users.ids)])
        result = groups.member_ids
        consenting = self.env['clio.reco.rating'].sudo().search(
            [('consent', '=', 'given')]).user_id
        result |= consenting
        return result.filtered(
            lambda u: u.active and not u.reco_is_machine and not u.reco_is_opted_out)
