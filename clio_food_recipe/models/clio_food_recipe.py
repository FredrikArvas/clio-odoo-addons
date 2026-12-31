from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from ..lib import ingredients
from ..lib.card_reader import UNREADABLE

DEFAULT_NAME = 'Nytt recept'

RATINGS = [('like', 'Gillar'), ('ok', 'Okej'), ('dislike', 'Gillar inte')]
# Gissningen om något man inte ätit hålls skild från betygen.
INTERESTS = [('tempting', 'Lockar'), ('not_tempting', 'Lockar inte')]
ANSWERS = [('like', 'Ätit: gillar'), ('ok', 'Ätit: okej'), ('dislike', 'Ätit: gillar inte'),
           ('tempting', 'Inte ätit: lockar'), ('not_tempting', 'Inte ätit: lockar inte')]
# Sparas aldrig: receptet räknas som obesvarat och kan komma tillbaka.
LATER = ('later', 'Vill inte svara nu')


class ClioFoodRecipe(models.Model):
    _name = 'clio.food.recipe'
    _description = 'Recept'
    _inherit = ['mail.thread', 'image.mixin']
    _order = 'name'

    name = fields.Char(
        string='Namn', required=True, tracking=True, default=lambda self: DEFAULT_NAME)
    card_ids = fields.One2many('clio.food.recipe.card', 'recipe_id', string='Receptkort')
    source = fields.Char(string='Källa', help='Bok, person eller webbplats.')
    url = fields.Char(string='Länk')
    ingredient_text = fields.Text(string='Ingredienslista', help='Klistra in, en per rad. En rad som börjar med # eller // räknas inte.')
    instructions = fields.Text(string='Gör så här')
    line_ids = fields.One2many(
        'clio.food.recipe.line', 'recipe_id', string='Ingredienser', copy=True)
    rating_ids = fields.One2many('clio.food.recipe.rating', 'recipe_id', string='Omdömen')
    is_confirmed = fields.Boolean(
        string='Ingredienserna kontrollerade', readonly=True, copy=False, tracking=True)
    like_count = fields.Integer(string='Gillar', compute='_compute_like_count', store=True)
    unmatched_count = fields.Integer(compute='_compute_unmatched_count')
    active = fields.Boolean(default=True)

    @api.depends('rating_ids.rating')
    def _compute_like_count(self):
        for rec in self:
            rec.like_count = len(rec.rating_ids.filtered(lambda r: r.rating == 'like'))

    @api.depends('line_ids.item_ids', 'line_ids.is_harmless')
    def _compute_unmatched_count(self):
        for rec in self:
            rec.unmatched_count = len(rec.line_ids.filtered(lambda l: not l._is_resolved()))

    def write(self, vals):
        if 'ingredient_text' in vals or 'line_ids' in vals:
            vals = dict(vals, is_confirmed=False)
        return super().write(vals)

    def action_read_ingredients(self):
        """Bygg raderna ur texten. Rader du redan rättat behåller sina val."""
        vocabulary = self.env['clio.food.item']._vocabulary()
        for rec in self:
            names = ingredients.split_lines(rec.ingredient_text)
            if not names:
                raise UserError('Klistra in ingredienslistan först.')
            old = {line.name: line for line in rec.line_ids}
            commands = [Command.clear()]
            for sequence, name in enumerate(names):
                line = old.get(name)
                if line:
                    item_ids, harmless = line.item_ids.ids, line.is_harmless
                else:
                    item_ids = sorted(ingredients.match_line(name, vocabulary))
                    harmless = not item_ids and ingredients.is_harmless(name)
                commands.append(Command.create({
                    'sequence': sequence, 'name': name, 'is_harmless': harmless,
                    'item_ids': [Command.set(item_ids)]}))
            rec.write({'line_ids': commands})

    def _drop_commented_lines(self):
        """Rader som kommenterats bort i texten efter inläsningen tas bort ur tabellen."""
        self.ensure_one()
        commented = ingredients.commented_lines(self.ingredient_text)
        commented -= set(ingredients.split_lines(self.ingredient_text))
        self.line_ids.filtered(lambda l: l.name in commented).unlink()

    def action_confirm_ingredients(self):
        for rec in self:
            rec._drop_commented_lines()
            if not rec.line_ids:
                raise UserError('Receptet har inga ingredienser. Läs in listan först.')
            unreadable = rec.line_ids.filtered(lambda l: UNREADABLE in l.name)
            text_lines = ingredients.without_comments(rec.ingredient_text)
            if unreadable or any(UNREADABLE in line for line in text_lines):
                raise UserError(
                    f'Det finns oläsliga ord, märkta {UNREADABLE}. Titta på kortet, rätta '
                    'i ingredienslistan och läs in den igen.')
            listed = set(rec.line_ids.mapped('name'))
            missing = [n for n in ingredients.split_lines(rec.ingredient_text) if n not in listed]
            if missing:
                raise UserError('Texten har rader som inte är inlästa: ' + ', '.join(missing))
            unresolved = rec.line_ids.filtered(lambda l: not l._is_resolved())
            if unresolved:
                raise UserError(
                    'Koppla ett födoämne eller markera "Inget att spåra" på: '
                    + ', '.join(unresolved.mapped('name')))
        self.write({'is_confirmed': True})


class ClioFoodRecipeLine(models.Model):
    _name = 'clio.food.recipe.line'
    _description = 'Receptets ingrediens'
    _order = 'recipe_id, sequence, id'

    recipe_id = fields.Many2one(
        'clio.food.recipe', string='Recept', required=True, index=True, ondelete='cascade')
    sequence = fields.Integer(default=1000)
    name = fields.Char(string='Rad i receptet', required=True)
    item_ids = fields.Many2many('clio.food.item', string='Födoämnen')
    is_harmless = fields.Boolean(string='Inget att spåra')

    def _is_resolved(self):
        self.ensure_one()
        return bool(self.item_ids) or self.is_harmless

    def _unconfirm(self):
        self.recipe_id.filtered('is_confirmed').is_confirmed = False

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._unconfirm()
        return lines

    def write(self, vals):
        self._unconfirm()
        result = super().write(vals)
        self._unconfirm()
        return result

    def unlink(self):
        self._unconfirm()
        return super().unlink()


class ClioFoodRecipeRating(models.Model):
    _name = 'clio.food.recipe.rating'
    _description = 'Omdöme om recept'
    _inherit = ['mail.thread']
    _order = 'recipe_id, partner_id'
    _rec_name = 'partner_id'

    recipe_id = fields.Many2one(
        'clio.food.recipe', string='Recept', required=True, index=True, ondelete='cascade')
    partner_id = fields.Many2one(
        'res.partner', string='Person', required=True, index=True, ondelete='cascade')
    rating = fields.Selection(RATINGS, string='Omdöme', tracking=True)
    interest = fields.Selection(
        INTERESTS, string='Inte ätit', tracking=True,
        help='Gissningen om en rätt man inte ätit. Ett omdöme gäller före den.')

    _recipe_partner_uniq = models.Constraint(
        'UNIQUE(recipe_id, partner_id)', 'Personen har redan ett omdöme om receptet.')
    _has_answer = models.Constraint(
        'CHECK(rating IS NOT NULL OR interest IS NOT NULL)',
        'Välj ett omdöme, eller om rätten lockar.')

    @api.model_create_multi
    def create(self, vals_list):
        return super(ClioFoodRecipeRating, self.with_context(mail_create_nosubscribe=True)).create(
            vals_list)
