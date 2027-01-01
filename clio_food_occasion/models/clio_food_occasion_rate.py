"""Omdömen om det som åts vid ett tillfälle: en rad per recept och person."""
from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from odoo.addons.clio_food_recipe.models.clio_food_recipe import ANSWERS


class ClioFoodOccasionRate(models.TransientModel):
    _name = 'clio.food.occasion.rate'
    _description = 'Omdömen om ett tillfälle'

    occasion_id = fields.Many2one('clio.food.occasion', required=True, ondelete='cascade')
    line_ids = fields.One2many('clio.food.occasion.rate.line', 'rate_id', string='Omdömen')
    without_recipe = fields.Char(string='Rätter utan recept', readonly=True)

    @api.model
    def _open(self, occasion):
        """Omdömen kommer bara från dem som var med."""
        if not occasion.participant_ids:
            raise UserError(
                'Lägg till vilka som var med först, som deltagare eller genom ett sällskap.')
        recipes = occasion.dish_ids.recipe_ids
        partners = occasion.participant_ids
        lines = []
        for recipe in recipes:
            answers = {r.partner_id.id: r.rating or r.interest for r in recipe.rating_ids}
            lines += [
                Command.create({
                    'recipe_id': recipe.id, 'partner_id': partner.id,
                    'answer': answers.get(partner.id)})
                for partner in partners]
        without = occasion.dish_ids.filtered(lambda d: not d.recipe_ids)
        wizard = self.create({
            'occasion_id': occasion.id, 'line_ids': lines,
            'without_recipe': ', '.join(without.mapped('display_name'))})
        return {
            'type': 'ir.actions.act_window', 'name': f'Omdömen: {occasion.name}',
            'res_model': self._name, 'res_id': wizard.id, 'views': [(False, 'form')],
            'target': 'new',
        }

    def action_save(self):
        """Tomma rader ändrar ingenting."""
        self.ensure_one()
        for line in self.line_ids.filtered('answer'):
            current = line.recipe_id._answers_of(line.partner_id)
            if current.get(line.recipe_id.id) != line.answer:
                line.recipe_id._record_answer(line.partner_id, line.answer)
        return {'type': 'ir.actions.act_window_close'}


class ClioFoodOccasionRateLine(models.TransientModel):
    _name = 'clio.food.occasion.rate.line'
    _description = 'Omdöme om ett recept vid ett tillfälle'
    _order = 'id'

    rate_id = fields.Many2one('clio.food.occasion.rate', required=True, ondelete='cascade')
    recipe_id = fields.Many2one('clio.food.recipe', string='Recept', required=True)
    partner_id = fields.Many2one('res.partner', string='Person', required=True)
    answer = fields.Selection(ANSWERS, string='Omdöme')
