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
    reco_is_opted_out = fields.Boolean(
        string='Deltar inte i andras förslag',
        help='Om ikryssat används varken betyg eller läsningar när andra får förslag '
             'eller betygskö, och betygen räknas inte i statistiken. Egna förslag påverkas inte.',
    )
    reco_group_ids = fields.Many2many(
        'clio.reco.group',
        'clio_reco_group_member_rel',
        'user_id',
        'group_id',
        string='Smakgrupper',
    )
    reco_genre_never_ids = fields.Many2many(
        'clio.media.genre', 'clio_reco_genre_never_rel', 'user_id', 'genre_id',
        string='Aldrig dessa genrer', help='Föreslås aldrig för personen.')
    reco_genre_avoid_ids = fields.Many2many(
        'clio.media.genre', 'clio_reco_genre_avoid_rel', 'user_id', 'genre_id',
        string='Helst inte dessa genrer', help='Hamnar långt ner bland förslagen.')
