import logging
import os

import requests

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from ..lib import card_reader

_logger = logging.getLogger(__name__)

MODEL_PARAM = 'clio_food_recipe.llm_model'
LIST_TIMEOUT_SECONDS = 30


class ClioFoodAiModel(models.TransientModel):
    _name = 'clio.food.ai.model'
    _description = 'AI-modell hos Anthropic'
    _order = 'id'

    name = fields.Char(string='Modell', required=True)
    model_id = fields.Char(string='Modell-id', required=True)


class ClioFoodAiSettings(models.TransientModel):
    _name = 'clio.food.ai.settings'
    _description = 'Val av AI-modell för receptkort'

    model_ids = fields.Many2many('clio.food.ai.model')
    model_id = fields.Many2one(
        'clio.food.ai.model', string='Modell', required=True,
        domain="[('id', 'in', model_ids)]")

    @api.model
    def _current_model(self):
        value = self.env['ir.config_parameter'].sudo().get_param(MODEL_PARAM)
        return value or card_reader.MODEL_HAIKU

    @api.model
    def _api_key(self):
        config = self.env['ir.config_parameter'].sudo()
        name = config.get_param('clio_food_recipe.llm_api_key_env') or 'ANTHROPIC_API_KEY'
        key = os.environ.get(name)
        if not key:
            raise UserError('Ingen API-nyckel är inställd på servern.')
        return key

    @api.model
    def _check_admin(self):
        if not self.env.user.has_group('base.group_system'):
            raise AccessError('Bara administratören kan byta AI-modell.')

    @api.model
    def _fetch_models(self):
        try:
            response = requests.get(
                card_reader.MODELS_URL, headers=card_reader.build_headers(self._api_key()),
                timeout=LIST_TIMEOUT_SECONDS)
            response.raise_for_status()
            found = card_reader.usable_models(response.json())
        except (requests.RequestException, ValueError) as exc:
            _logger.warning('clio_food_recipe: modellistan gick inte att hämta: %s',
                            type(exc).__name__)
            raise UserError('Kunde inte hämta modellistan från Anthropic.') from exc
        if not found:
            raise UserError('Anthropic svarade utan någon modell som kan läsa bilder.')
        return found

    @api.model
    def action_open(self):
        """Öppna valet med den lista Anthropic erbjuder just nu."""
        self._check_admin()
        found = self._fetch_models()
        current = self._current_model()
        if current not in dict(found):
            found.append((current, f'{current} (finns inte i listan längre)'))
        options = self.env['clio.food.ai.model'].create(
            [{'model_id': model_id, 'name': name} for model_id, name in found])
        wizard = self.create({
            'model_ids': [(6, 0, options.ids)],
            'model_id': options.filtered(lambda o: o.model_id == current)[:1].id,
        })
        return {
            'type': 'ir.actions.act_window', 'name': 'AI-modell', 'res_model': self._name,
            'res_id': wizard.id, 'views': [(False, 'form')], 'target': 'new',
        }

    def action_save(self):
        self.ensure_one()
        self._check_admin()
        self.env['ir.config_parameter'].sudo().set_param(MODEL_PARAM, self.model_id.model_id)
        return {'type': 'ir.actions.act_window_close'}
