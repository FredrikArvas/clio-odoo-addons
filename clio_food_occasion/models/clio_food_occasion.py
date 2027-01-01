"""Vad åt vi, och vad drack vi: tillfälle, meny, rätt och dryck.

Sällskap och recept finns redan. Deltagarna sparas på tillfället, eftersom alla i ett
sällskap inte kommer varje gång och gäster kan komma utan att höra till något.
"""
from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class ClioFoodOccasion(models.Model):
    _name = 'clio.food.occasion'
    _description = 'Tillfälle'
    _inherit = ['mail.thread']
    _order = 'date desc, id desc'

    name = fields.Char(string='Namn', required=True, tracking=True)
    date = fields.Date(
        string='Datum', required=True, tracking=True, default=fields.Date.context_today)
    place = fields.Char(string='Plats', tracking=True)
    circle_ids = fields.Many2many('clio.food.circle', string='Sällskap')
    participant_ids = fields.Many2many('res.partner', string='Deltagare')
    menu_ids = fields.One2many(
        'clio.food.menu', 'occasion_id', string='Menyer', copy=True)
    drink_ids = fields.One2many('clio.food.drink', 'occasion_id', string='Drycker')
    dish_names = fields.Char(string='Vi åt', compute='_compute_dish_names', store=True)
    participant_count = fields.Integer(
        string='Antal deltagare', compute='_compute_participant_count', store=True)
    note = fields.Text(string='Anteckningar')

    @api.depends('menu_ids.dish_ids.name', 'menu_ids.dish_ids.recipe_ids.name')
    def _compute_dish_names(self):
        for occasion in self:
            occasion.dish_names = ', '.join(
                dish.display_name for dish in occasion.menu_ids.dish_ids)

    @api.depends('participant_ids')
    def _compute_participant_count(self):
        for occasion in self:
            occasion.participant_count = len(occasion.participant_ids)

    def _circle_members(self, circles):
        return circles.membership_ids.filtered(lambda m: not m.is_pending).partner_id

    @api.onchange('circle_ids')
    def _onchange_circle_ids(self):
        """Fyll på med medlemmarna. Den som tagits bort för hand i listan kan komma
        tillbaka om sällskapen ändras igen."""
        added = self._circle_members(self.circle_ids._origin) - self.participant_ids._origin
        if added:
            self.participant_ids = [Command.link(partner.id) for partner in added]

    def _recipes(self):
        return self.menu_ids.dish_ids.recipe_ids

    def action_check_guests(self):
        """"Vad kan jag laga?" för just deltagarna."""
        self.ensure_one()
        if not self.participant_ids:
            raise UserError('Lägg till deltagare först.')
        wizard = self.env['clio.food.recipe.choose'].create(
            {'partner_ids': [Command.set(self.participant_ids.ids)]})
        wizard.action_run()
        return wizard._reopen()

    def action_ratings(self):
        """Deltagarnas omdömen om det som åts, att läsa och fylla i."""
        self.ensure_one()
        recipes = self._recipes()
        if not recipes:
            raise UserError('Ingen rätt har något recept att sätta omdöme på.')
        context = {'search_default_group_recipe': 1}
        if len(recipes) == 1:
            context['default_recipe_id'] = recipes.id
        return {
            'type': 'ir.actions.act_window', 'name': f'Omdömen: {self.name}',
            'res_model': 'clio.food.recipe.rating', 'view_mode': 'list,form',
            'views': [(False, 'list'), (False, 'form')],
            'domain': [('recipe_id', 'in', recipes.ids),
                       ('partner_id', 'in', self.participant_ids.ids)],
            'context': context,
        }


class ClioFoodMenu(models.Model):
    _name = 'clio.food.menu'
    _description = 'Meny'
    _order = 'occasion_id, sequence, id'

    occasion_id = fields.Many2one(
        'clio.food.occasion', string='Tillfälle', required=True, index=True,
        ondelete='cascade')
    sequence = fields.Integer(default=10)
    name = fields.Char(string='Meny', required=True, help='Till exempel Lunch eller Middag.')
    dish_ids = fields.One2many('clio.food.dish', 'menu_id', string='Rätter', copy=True)
    dish_names = fields.Char(string='Rätter i menyn', compute='_compute_dish_names')

    @api.depends('dish_ids.name', 'dish_ids.recipe_ids.name')
    def _compute_dish_names(self):
        for menu in self:
            menu.dish_names = ', '.join(dish.display_name for dish in menu.dish_ids)


class ClioFoodDish(models.Model):
    _name = 'clio.food.dish'
    _description = 'Rätt'
    _order = 'menu_id, sequence, id'

    menu_id = fields.Many2one(
        'clio.food.menu', string='Meny', required=True, index=True, ondelete='cascade')
    sequence = fields.Integer(default=10)
    # Får lämnas tomt när det finns recept: då gäller receptens namn.
    name = fields.Char(string='Rätt')
    recipe_ids = fields.Many2many('clio.food.recipe', string='Recept')

    @api.depends('name', 'recipe_ids.name')
    def _compute_display_name(self):
        for dish in self:
            dish.display_name = dish.name or ', '.join(dish.recipe_ids.mapped('name'))

    # menu_id finns alltid med vid skapandet, så att en helt tom rätt också prövas.
    @api.constrains('menu_id', 'name', 'recipe_ids')
    def _check_content(self):
        for dish in self:
            if not dish.name and not dish.recipe_ids:
                raise UserError('Skriv vad rätten heter eller välj ett recept.')


class ClioFoodDrink(models.Model):
    _name = 'clio.food.drink'
    _description = 'Dryck'
    _order = 'occasion_id, sequence, id'

    occasion_id = fields.Many2one(
        'clio.food.occasion', string='Tillfälle', required=True, index=True,
        ondelete='cascade')
    sequence = fields.Integer(default=10)
    name = fields.Char(string='Dryck', required=True)
    comment = fields.Char(string='Kommentar', help='Till exempel vad den passade till.')
