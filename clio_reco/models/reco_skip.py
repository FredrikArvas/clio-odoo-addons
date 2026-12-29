from odoo import fields, models


class RecoSkip(models.Model):
    """"Inte läst": verket ska inte föreslås för betyg igen.

    Skilt från läsningarna, eftersom motorn och statistiken läser därifrån.
    """

    _name = 'clio.reco.skip'
    _description = 'Inte läst/sett'

    user_id = fields.Many2one('res.users', string='Person', required=True, index=True,
                              ondelete='cascade', default=lambda self: self.env.user)
    work_id = fields.Many2one('clio.media.work', string='Verk', required=True, index=True,
                              ondelete='cascade')

    is_unwanted = fields.Boolean(
        string='Vill inte', help='Vill inte läsa eller se: föreslås inte för personen.')

    _unique_user_work = models.Constraint(
        'UNIQUE(user_id, work_id)',
        'Verket är redan noterat som inte läst.',
    )
