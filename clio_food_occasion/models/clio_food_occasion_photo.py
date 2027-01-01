"""Foton på menykort, och avläsningen av dem."""
import base64

from odoo import Command, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools.image import image_process

from odoo.addons.clio_food_recipe.lib import card_reader

from ..lib import menu_reader
from .clio_food_beverage import exact_pattern

AI_GROUP = 'clio_food_recipe.group_clio_food_ai'
MAX_PHOTOS = 4
# Längsta sidan i bilden som skickas: räcker för ett tryckt kort, håller ner kostnaden.
SEND_SIZE = (2000, 2000)


def _parse(data):
    try:
        return menu_reader.clean(card_reader.response_json(data))
    except ValueError as exc:
        raise card_reader.CardError(str(exc)) from exc


class ClioFoodOccasionPhoto(models.Model):
    _name = 'clio.food.occasion.photo'
    _description = 'Foto till ett tillfälle'
    _order = 'occasion_id, id'

    occasion_id = fields.Many2one(
        'clio.food.occasion', string='Tillfälle', required=True, index=True,
        ondelete='cascade')
    image = fields.Image(string='Bild', required=True, max_width=2400, max_height=2400)


class ClioFoodOccasion(models.Model):
    _inherit = 'clio.food.occasion'

    photo_ids = fields.One2many('clio.food.occasion.photo', 'occasion_id', string='Foton')

    def action_read_menu(self):
        """Läs av fotona. Bara det som är tomt fylls i, och användaren kontrollerar."""
        self.ensure_one()
        if not self.env.user.has_group(AI_GROUP):
            raise AccessError('Du har inte behörighet att läsa av kort.')
        self.check_access('write')
        if not self.photo_ids:
            raise UserError('Lägg till minst ett foto och spara.')
        if len(self.photo_ids) > MAX_PHOTOS:
            raise UserError(f'Högst {MAX_PHOTOS} foton kan läsas av.')
        if self.food_text and self.dish_ids and self.drink_ids:
            raise UserError('Allt är redan ifyllt. Töm det du vill få avläst på nytt.')
        images = [
            image_process(base64.b64decode(photo.image), size=SEND_SIZE,
                          output_format='JPEG', quality=85)
            for photo in self.photo_ids
        ]
        parsed, used = self.env['clio.food.ai.settings']._call_reader(
            images, _parse, **menu_reader.REQUEST)
        self._fill_from_menu(parsed)
        self.message_post(body=(
            f"Menyn avläst med {used['model']}: {used['input']} tokens in, "
            f"{used['output']} ut."))

    def _fill_from_menu(self, parsed):
        values = {}
        if not self.food_text and parsed['text']:
            values['food_text'] = parsed['text']
        if not self.dish_ids:
            values['dish_ids'] = [
                Command.create({'name': name, 'sequence': number})
                for number, name in enumerate(parsed['dishes'])]
        if not self.drink_ids:
            values['drink_ids'] = [
                Command.create(self._drink_values(drink, number))
                for number, drink in enumerate(parsed['drinks'])]
        self.write(values)

    def _drink_values(self, drink, sequence):
        values = {'sequence': sequence}
        producer = self.env['res.partner']
        if drink['producer']:
            producer = self._find_or_create_producer(drink['producer'])
            if not producer:
                values['comment'] = f"Producent: {drink['producer']}"
        values['beverage_id'] = self.env['clio.food.beverage']._find_or_create(
            drink['name'], producer, drink['vintage']).id
        return values

    def _find_or_create_producer(self, name):
        partners = self.env['res.partner']
        found = partners.search([('name', '=ilike', exact_pattern(name))], limit=1)
        if found or not partners.has_access('create'):
            return found
        return partners.create({'name': name, 'is_company': True})
