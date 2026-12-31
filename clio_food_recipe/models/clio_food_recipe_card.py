import base64
import logging

import requests

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools.image import image_process

from ..lib import card_reader
from .clio_food_recipe import DEFAULT_NAME
from .clio_food_recipe_rights import NO_ATTEST

_logger = logging.getLogger(__name__)

AI_GROUP = 'clio_food_recipe.group_clio_food_ai'
# Under Odoos tidsgräns för en begäran (120 s som förval).
TIMEOUT_SECONDS = 100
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
        parsed, used = self._call_card_reader(images)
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

    @api.model
    def _call_card_reader(self, images):
        model = self.env['clio.food.ai.settings']._current_model()
        body = card_reader.build_request(images, model)
        api_key = self.env['clio.food.ai.settings']._api_key()
        try:
            response = requests.post(
                card_reader.ANTHROPIC_URL,
                headers=card_reader.build_headers(api_key, body),
                json=body,
                timeout=TIMEOUT_SECONDS,
            )
            response.raise_for_status()
            data = response.json()
            usage = data.get('usage') or {}
            _logger.info(
                'clio_food_recipe: %s uid=%s tokens in=%s ut=%s', data.get('model'),
                self.env.uid, usage.get('input_tokens'), usage.get('output_tokens'))
            used = {'model': data.get('model') or model,
                    'input': usage.get('input_tokens'), 'output': usage.get('output_tokens')}
            return card_reader.parse_response(data), used
        except card_reader.CardError as exc:
            raise UserError(str(exc)) from exc
        except requests.Timeout as exc:
            _logger.warning('clio_food_recipe: timeout vid avläsning')
            raise UserError('AI-tjänsten svarade inte i tid. Försök igen.') from exc
        except (requests.RequestException, ValueError) as exc:
            failed = getattr(exc, 'response', None)
            status = getattr(failed, 'status_code', None)
            _logger.warning(
                'clio_food_recipe: fel vid avläsning %s status=%s %s', type(exc).__name__,
                status, (failed.text[:500] if failed is not None else ''))
            if status == 429:
                raise UserError('För många avläsningar just nu. Vänta en minut.') from exc
            raise UserError(f'Avläsningen misslyckades ({status or type(exc).__name__}).') from exc
