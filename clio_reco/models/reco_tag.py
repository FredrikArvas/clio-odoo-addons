from odoo import fields, models


class RecoTag(models.Model):
    """Personens egna etiketter på en läsning, t.ex. Goodreads-taggar."""

    _name = 'clio.reco.tag'
    _description = 'Läsningstagg'
    _order = 'name'

    name = fields.Char(required=True, string='Tagg')

    _unique_name = models.UniqueIndex('(name)', 'Taggen finns redan.')
