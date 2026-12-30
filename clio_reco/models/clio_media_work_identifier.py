from odoo import api, fields, models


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

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._retry_cover()
        return records

    def write(self, vals):
        result = super().write(vals)
        if 'value' in vals or 'scheme' in vals:
            self._retry_cover()
        return result

    def _retry_cover(self):
        """Ett nytt ISBN kan ha ett omslag även om de tidigare saknade."""
        works = self.filtered(lambda i: i.scheme == 'isbn').work_id
        works.filtered(lambda w: w.cover_state == 'missing').cover_state = False
