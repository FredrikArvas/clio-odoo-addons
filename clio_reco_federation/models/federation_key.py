from odoo import fields, models


class ClioRecoFederationKey(models.TransientModel):
    _name = 'clio.reco.federation.key'
    _description = 'Federation: visa ny hämtningsnyckel'

    key = fields.Char(string='Nyckel', readonly=True)
