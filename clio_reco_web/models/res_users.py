from odoo import fields, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    reco_show_likes = fields.Boolean(
        string='Visa gillade titlar för smakgruppen',
        help='Om ikryssat ser gruppmedlemmar i "Var möts vi?" vilka titlar personen gett '
             'betyg 4 eller 5, och personens genreval.',
    )
