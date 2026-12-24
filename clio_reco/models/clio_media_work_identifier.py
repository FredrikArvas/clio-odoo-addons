from odoo import fields, models


class ClioMediaWorkIdentifier(models.Model):
    _inherit = 'clio.media.work.identifier'

    scheme = fields.Selection(
        selection_add=[
            ('goodreads', 'Goodreads'),
            ('imdb', 'IMDb'),
            ('storytel', 'Storytel'),
        ],
        ondelete={'goodreads': 'cascade', 'imdb': 'cascade', 'storytel': 'cascade'},
    )
