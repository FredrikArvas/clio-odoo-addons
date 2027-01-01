import base64
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools.image import image_process

from ..lib import card_reader
from .clio_food_recipe import DEFAULT_NAME
from .clio_food_recipe_rights import NO_ATTEST

AI_GROUP = 'clio_food_recipe.group_clio_food_ai'
MAX_CARDS = 4
# Längsta sidan i bilden som skickas: räcker för handstil, håller ner kostnaden.
SEND_SIZE = (2000, 2000)


class ClioFoodRecipeCard(models.Model):
    _name = 'clio.food.recipe.card'
    _description = 'Fotograferat receptkort'
    _order = 'recipe_id, id'

    recipe_id = fields.Many2one(
        'clio.food.recipe', string='Recept', required=True, index=True, ondelete='cascade')
    image = fields.Image(string='Bild', required=True, max_width=2400, max_height=2400)

    def _unattest(self):
        """Nya eller bytta kort omfattas inte av ett tidigare intyg."""
        self.recipe_id.filtered('attested_by_id').sudo().write(dict(NO_ATTEST))

    @api.model_create_multi
    def create(self, vals_list):
        cards = super().create(vals_list)
        cards._unattest()
        return cards

    def write(self, vals):
        result = super().write(vals)
        if 'image' in vals or 'recipe_id' in vals:
            self._unattest()
        return result


class ClioFoodRecipe(models.Model):
    _inherit = 'clio.food.recipe'

    def action_read_cards(self):
        """Skriv av korten till ingredienslistan. Användaren kontrollerar efteråt."""
        self.ensure_one()
        if not self.env.user.has_group(AI_GROUP):
            raise AccessError('Du har inte behörighet att läsa av receptkort.')
        self.check_access('write')
        if not self.card_ids:
            raise UserError('Lägg till minst ett foto under Receptkort och spara.')
        if len(self.card_ids) > MAX_CARDS:
            raise UserError(f'Högst {MAX_CARDS} foton per recept.')
        if self.ingredient_text:
            raise UserError('Töm ingredienslistan först, så att inget skrivs över.')
        images = [
            image_process(base64.b64decode(card.image), size=SEND_SIZE, output_format='JPEG', quality=85)
            for card in self.card_ids
        ]
        parsed, used = self.env['clio.food.ai.settings']._call_reader(
            images, card_reader.parse_response)
        values = {'ingredient_text': '\n'.join(parsed['ingredients'])}
        if parsed['title'] and self.name == DEFAULT_NAME:
            values['name'] = parsed['title']
        if parsed['instructions'] and not self.instructions:
            values['instructions'] = parsed['instructions']
        self.write(values)
        self.action_read_ingredients()
        self.message_post(body=(
            f"Kortet avläst med {used['model']}: {used['input']} tokens in, "
            f"{used['output']} ut."))
