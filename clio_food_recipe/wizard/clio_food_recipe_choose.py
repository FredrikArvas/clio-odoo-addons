from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.clio_food.lib import resolve
from odoo.addons.clio_food.models.clio_food_preference import LEVELS

from ..lib.evaluate import evaluate

VERDICTS = [('ok', 'Kan lagas'), ('check', 'Kontrollera först'), ('blocked', 'Går inte')]


class ClioFoodRecipeChoose(models.TransientModel):
    _name = 'clio.food.recipe.choose'
    _description = 'Vad kan jag laga?'

    circle_id = fields.Many2one('clio.food.circle', string='Sällskap')
    partner_ids = fields.Many2many('res.partner', string='Gäster')
    state = fields.Selection([('draft', 'Val'), ('done', 'Resultat')], default='draft')
    ok_ids = fields.One2many(
        'clio.food.recipe.choose.line', 'choose_id', domain=[('verdict', '=', 'ok')])
    check_ids = fields.One2many(
        'clio.food.recipe.choose.line', 'choose_id', domain=[('verdict', '=', 'check')])
    blocked_ids = fields.One2many(
        'clio.food.recipe.choose.line', 'choose_id', domain=[('verdict', '=', 'blocked')])
    unknown_ids = fields.Many2many(
        'res.partner', 'clio_food_recipe_choose_unknown_rel', 'choose_id', 'partner_id',
        string='Vet inget om')
    unknown_count = fields.Integer(compute='_compute_unknown_count')

    @api.onchange('circle_id')
    def _onchange_circle_id(self):
        if self.circle_id:
            self.partner_ids = self.circle_id.membership_ids.partner_id

    @api.depends('unknown_ids')
    def _compute_unknown_count(self):
        for rec in self:
            rec.unknown_count = len(rec.unknown_ids)

    def action_run(self):
        self.ensure_one()
        if not self.partner_ids:
            raise UserError('Välj minst en gäst.')
        lines = self.env['clio.food.recipe.choose.line']
        lines.search([('choose_id', '=', self.id)]).unlink()
        lines.create([dict(v, choose_id=self.id) for v in self._verdicts(self.partner_ids)])
        # Det jag inte får se är okänt, aldrig riskfritt.
        visible = self.partner_ids._food_visible_among()
        self.unknown_ids = self.partner_ids.filtered(
            lambda p: p not in visible or not p.food_confirmed_date)
        self.state = 'done'
        return self._reopen()

    def action_back(self):
        self.ensure_one()
        self.state = 'draft'
        return self._reopen()

    def _reopen(self):
        return {
            'type': 'ir.actions.act_window', 'name': 'Vad kan jag laga?',
            'res_model': self._name, 'res_id': self.id, 'view_mode': 'form', 'target': 'new',
        }

    @api.model
    def _verdicts(self, partners, recipes=None):
        """En rad per recept för de här gästerna. Utan ``recipes`` bedöms alla."""
        items = self.env['clio.food.item']
        parents, contains = items._parent_map(), items._contains_map()
        guest_rules = {
            partner: {p.item_id.id: p.level for p in partner.food_preference_ids}
            for partner in partners
        }
        values = []
        if recipes is None:
            Recipe = self.env['clio.food.recipe']
            recipes = Recipe.search(Recipe._shown_domain())
        for recipe in recipes:
            found = evaluate(
                recipe.line_ids.item_ids.ids, guest_rules, parents, contains,
                resolve.effective_rule, resolve.EXCLUDING)
            ratings = recipe.rating_ids.filtered(lambda r: r.partner_id in partners)
            likes = ratings.filtered(lambda r: r.rating == 'like').partner_id
            dislikes = ratings.filtered(lambda r: r.rating == 'dislike').partner_id
            verdict = ('blocked' if found['blocked']
                       else 'check' if found['check'] or not recipe.is_confirmed
                       else 'ok')
            reasons = [] if recipe.is_confirmed else ['Ingredienserna är inte kontrollerade']
            reasons += self._describe(found['blocked'] or found['check'])
            avoid = self._describe(found['avoid'])
            avoid += [f'{p.name} (gillar inte rätten)' for p in dislikes]
            values.append({
                'recipe_id': recipe.id,
                'verdict': verdict,
                'reason': ', '.join(reasons),
                'avoid': ', '.join(avoid),
                'liked_by': ', '.join(likes.mapped('name')),
                'score': len(likes) - len(dislikes) - len({g for g, _i, _l in found['avoid']}),
            })
        return values

    @api.model
    def _describe(self, hits):
        labels = dict(LEVELS)
        items = self.env['clio.food.item']
        return [f'{guest.name}: {items.browse(item_id).name.lower()} ({labels[level].lower()})'
                for guest, item_id, level in hits]


class ClioFoodRecipeChooseLine(models.TransientModel):
    _name = 'clio.food.recipe.choose.line'
    _description = 'Vad kan jag laga? (rad)'
    _order = 'score desc, id'

    choose_id = fields.Many2one('clio.food.recipe.choose', required=True, ondelete='cascade')
    recipe_id = fields.Many2one(
        'clio.food.recipe', string='Recept', required=True, ondelete='cascade')
    image = fields.Image(related='recipe_id.image_128', string='Bild')
    verdict = fields.Selection(VERDICTS, required=True)
    score = fields.Integer(string='Poäng')
    liked_by = fields.Char(string='Gillas av')
    avoid = fields.Char(string='Undvik helst')
    reason = fields.Char(string='Varför')

    def action_open_recipe(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'res_model': 'clio.food.recipe',
            'res_id': self.recipe_id.id, 'views': [(False, 'form')], 'target': 'current',
        }
