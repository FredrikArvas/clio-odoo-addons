"""Betygsätt recept i backoffice: fem i taget, för en valfri person.

Recepten ligger i fem fasta platser på guiden, inte som rader i en lista: då går
radioknapparna att klicka på direkt.
"""
from odoo import Command, api, fields, models

from ..lib.suggest import ROUND_SIZE
from ..models.clio_food_recipe import ANSWERS, LATER

SLOTS = range(1, ROUND_SIZE + 1)


class ClioFoodRecipeReview(models.TransientModel):
    _name = 'clio.food.recipe.review'
    _description = 'Betygsätt recept'

    partner_id = fields.Many2one(
        'res.partner', string='Person', required=True,
        default=lambda self: self.env.user.partner_id)
    skip_ids = fields.Many2many('clio.food.recipe', string='Visade utan svar')
    answered_count = fields.Integer(string='Besvarade', compute='_compute_answered_count')

    # Samma fält för varje plats: recept_1, källa_1, svar_1 och så vidare.
    for _slot in SLOTS:
        _recipe = f'recipe_{_slot}_id'
        vars()[_recipe] = fields.Many2one('clio.food.recipe', string=f'Recept {_slot}')
        vars()[f'image_{_slot}'] = fields.Image(
            related=f'{_recipe}.image_512', string=f'Bild {_slot}')
        vars()[f'dish_type_{_slot}'] = fields.Selection(
            related=f'{_recipe}.dish_type', string=f'Rättyp {_slot}')
        vars()[f'source_{_slot}'] = fields.Char(
            related=f'{_recipe}.source', string=f'Källa {_slot}')
        vars()[f'url_{_slot}'] = fields.Char(related=f'{_recipe}.url', string=f'Länk {_slot}')
        vars()[f'answer_{_slot}'] = fields.Selection(
            ANSWERS + [LATER], string=f'Svar {_slot}')
    del _slot, _recipe

    @api.depends('partner_id', *(f'answer_{slot}' for slot in SLOTS))
    def _compute_answered_count(self):
        Rating = self.env['clio.food.recipe.rating']
        for rec in self:
            rec.answered_count = Rating.search_count(
                [('partner_id', '=', rec.partner_id.id), ('recipe_id.active', '=', True)])

    def _shown(self):
        """(recept, svar) för de platser som är fyllda. Utan svar är svaret False."""
        return [(self[f'recipe_{slot}_id'],
                 self[f'answer_{slot}'] != LATER[0] and self[f'answer_{slot}'])
                for slot in SLOTS if self[f'recipe_{slot}_id']]

    def _fill(self):
        """Lägg nästa omgång på platserna och töm svaren."""
        recipes = (self.env['clio.food.recipe']._suggest_for(self.partner_id, self.skip_ids.ids)
                   if self.partner_id else self.env['clio.food.recipe'])
        for slot in SLOTS:
            self[f'recipe_{slot}_id'] = recipes[slot - 1:slot]
            self[f'answer_{slot}'] = False

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        self.skip_ids = False
        self._fill()

    @api.model
    def _open(self, partner=None):
        review = self.create({'partner_id': (partner or self.env.user.partner_id).id})
        review._fill()
        return review._reopen()

    def _save_answers(self):
        self.ensure_one()
        for recipe, answer in self._shown():
            if answer:
                recipe._record_answer(self.partner_id, answer)

    def action_save_next(self):
        self._save_answers()
        self.skip_ids = [Command.link(recipe.id)
                         for recipe, answer in self._shown() if not answer]
        self._fill()
        return self._reopen()

    def action_save_close(self):
        self._save_answers()
        return {'type': 'ir.actions.act_window_close'}

    def _reopen(self):
        return {
            'type': 'ir.actions.act_window', 'name': 'Betygsätt recept',
            'res_model': self._name, 'res_id': self.id,
            'views': [(False, 'form')], 'target': 'new',
        }
