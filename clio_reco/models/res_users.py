from odoo import fields, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    reco_is_machine = fields.Boolean(
        string='Maskinkonto (smakrådgivare)',
        help='Importkonton och liknande. Blir aldrig smaktvilling.',
    )
    reco_show_as_twin = fields.Boolean(
        string='Visa namn som smaktvilling',
        help='Om ikryssat får namnet visas när personen är smaktvilling åt andra.',
    )
    reco_group_ids = fields.Many2many(
        'clio.reco.group',
        'clio_reco_group_member_rel',
        'user_id',
        'group_id',
        string='Smakgrupper',
    )
