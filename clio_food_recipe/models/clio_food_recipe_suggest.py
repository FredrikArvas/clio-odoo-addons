"""Svaren på recept och vilka recept som står på tur."""
from odoo import api, fields, models

from odoo.addons.clio_food.lib import resolve

from ..lib import dish_type, suggest
from .clio_food_recipe import INTERESTS

DISH_TYPES = [
    ('starter', 'Förrätt'), ('main', 'Huvudrätt'), ('bread', 'Bröd'), ('baking', 'Bakverk'),
    ('dessert', 'Dessert och glass'), ('side', 'Tillbehör'),
]


class ClioFoodRecipe(models.Model):
    _inherit = 'clio.food.recipe'

    dish_type = fields.Selection(
        DISH_TYPES, string='Rättyp', compute='_compute_dish_type', store=True,
        readonly=False, precompute=True, tracking=True,
        help='Gissas ur namnet när fältet är tomt. Rätta vid behov.')

    @api.depends('name')
    def _compute_dish_type(self):
        for rec in self:
            if not rec.dish_type:
                rec.dish_type = dish_type.guess(rec.name)

    def _record_answer(self, partner, answer):
        """Spara ett svar. "Inte ätit" tar bort ett omdöme, ett omdöme behåller gissningen."""
        self.ensure_one()
        values = ({'interest': answer, 'rating': False} if answer in dict(INTERESTS)
                  else {'rating': answer})
        existing = self.rating_ids.filtered(lambda r: r.partner_id == partner)
        if existing:
            existing.write(values)
        else:
            self.env['clio.food.recipe.rating'].create(
                dict(values, recipe_id=self.id, partner_id=partner.id))
            # Kör man i sudo ska även nästa läsning se raden.
            self.invalidate_recordset(['rating_ids'])

    def _answers_of(self, partner):
        """{recept_id: svar}, där omdömet gäller före gissningen."""
        return {r.recipe_id.id: r.rating or r.interest
                for r in self.rating_ids if r.partner_id == partner}

    def _features(self, parents):
        found = set(self.line_ids.item_ids.ids)
        for item_id in list(found):
            current = parents.get(item_id)
            while current and current not in found:
                found.add(current)
                current = parents.get(current)
        return found

    def _suggestion_data(self, partner):
        parents = self.env['clio.food.item']._parent_map()
        return [{
            'id': rec.id,
            'dish_type': rec.dish_type or None,
            'features': rec._features(parents),
            'popularity': len(rec.rating_ids.filtered(
                lambda r: r.partner_id != partner
                and (r.rating == 'like' or r.interest == 'tempting'))),
        } for rec in self]

    @api.model
    def _suggest_for(self, partner, skip_ids=(), dish_type=None):
        """Nästa recept att fråga om. Det personen inte får äta frågas det inte om."""
        recipes = self.search(self._shown_domain())
        verdicts = self.env['clio.food.recipe.choose']._verdicts(partner, recipes)
        parents = self.env['clio.food.item']._parent_map()
        rules = {p.item_id.id: p.level for p in partner.food_preference_ids}
        disliked = {
            item_id for item_id in rules
            if (resolve.effective_rule(item_id, rules, parents) or ('',))[0] == 'dislike'}
        picked = suggest.suggest(
            recipes._suggestion_data(partner), recipes._answers_of(partner),
            disliked=disliked, skip=set(skip_ids),
            # Andra rättyper döljs men deras svar räknas fortfarande i urvalet.
            hidden={v['recipe_id'] for v in verdicts if v['verdict'] == 'blocked'}
            | set(recipes.filtered(lambda r: dish_type and r.dish_type != dish_type).ids))
        return self.browse(picked)


class ResPartner(models.Model):
    _inherit = 'res.partner'

    def action_rate_recipes(self):
        self.ensure_one()
        return self.env['clio.food.recipe.review']._open(self)
