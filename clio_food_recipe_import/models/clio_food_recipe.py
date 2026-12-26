from odoo import fields, models

from ..lib import scrape


class ClioFoodRecipe(models.Model):
    _inherit = 'clio.food.recipe'

    import_page_id = fields.Many2one(
        'clio.food.recipe.import.page', string='Importerad sida', readonly=True,
        index=True, copy=False, ondelete='set null')
    # Vad importen själv skrev. Avviker receptet har någon redigerat det.
    import_hash = fields.Char(readonly=True, copy=False)
    # Vad webbplatsen visade senast, så att samma ändring bara anmäls en gång.
    source_hash = fields.Char(readonly=True, copy=False)
    is_missing_in_source = fields.Boolean(
        string='Saknas på webbplatsen', readonly=True, copy=False)

    def _content_hash(self):
        self.ensure_one()
        return scrape.digest(self.name, self.ingredient_text or '', self.instructions or '')
