from odoo import api, fields, models
from odoo.exceptions import ValidationError

# EU:s 14 allergener (förordning 1169/2011, bilaga II)
ALLERGENS = [
    ('gluten', 'Spannmål som innehåller gluten'),
    ('crustaceans', 'Kräftdjur'),
    ('eggs', 'Ägg'),
    ('fish', 'Fisk'),
    ('peanuts', 'Jordnötter'),
    ('soy', 'Sojabönor'),
    ('milk', 'Mjölk'),
    ('tree_nuts', 'Nötter'),
    ('celery', 'Selleri'),
    ('mustard', 'Senap'),
    ('sesame', 'Sesam'),
    ('sulphites', 'Svaveldioxid och sulfit'),
    ('lupin', 'Lupin'),
    ('molluscs', 'Blötdjur'),
]


class ClioFoodItem(models.Model):
    _name = 'clio.food.item'
    _description = 'Födoämne'
    _inherit = ['mail.thread']
    _parent_store = True
    _order = 'complete_name'
    _rec_name = 'complete_name'
    _rec_names_search = ['name', 'synonyms']

    name = fields.Char(string='Namn', required=True, tracking=True)
    complete_name = fields.Char(
        string='Födoämne', compute='_compute_complete_name', store=True, recursive=True)
    parent_id = fields.Many2one(
        'clio.food.item', string='Familj', index=True, ondelete='restrict', tracking=True)
    parent_path = fields.Char(index=True)
    child_ids = fields.One2many('clio.food.item', 'parent_id', string='I familjen')
    allergen = fields.Selection(ALLERGENS, string='Allergen (EU)', tracking=True)
    synonyms = fields.Char(string='Andra namn', help='Används vid sökning.')
    is_group = fields.Boolean(
        string='Huvudgrupp', help='Bara en rubrik i trädet. Matchar inte recepttext.')
    active = fields.Boolean(default=True)
    is_user_added = fields.Boolean(
        string='Tillagt i portalen', readonly=True, copy=False,
        help='Se över familj, allergen och stavning, och ta sedan bort markeringen.')

    _name_uniq = models.UniqueIndex('(lower(name))', 'Födoämnet finns redan.')

    @api.depends('name', 'parent_id.complete_name')
    def _compute_complete_name(self):
        for rec in self:
            if rec.parent_id:
                rec.complete_name = f'{rec.parent_id.complete_name} / {rec.name}'
            else:
                rec.complete_name = rec.name

    @api.model
    def name_create(self, name):
        """Snabbskapande från ett valfält. Standardvägen skriver _rec_name, som här
        räknas fram ur namnet."""
        item = self.create({'name': name.strip()})
        return item.id, item.display_name

    @api.constrains('parent_id')
    def _check_parent_id(self):
        if self._has_cycle():
            raise ValidationError('Ett födoämne kan inte ingå i sin egen familj.')

    @api.model
    def _find_by_name(self, name):
        """Födoämnet med det namnet eller andra namnet, oavsett skiftläge."""
        wanted = name.casefold()
        for item in self.with_context(active_test=False).search([]):
            names = [item.name] + (item.synonyms or '').split(',')
            if wanted in (n.strip().casefold() for n in names):
                return item
        return self.browse()

    def action_reviewed(self):
        self.write({'is_user_added': False})

    @api.model
    def _parent_map(self):
        """{id: parent_id} för hela trädet, även arkiverade."""
        items = self.with_context(active_test=False).search([])
        return {item.id: item.parent_id.id or None for item in items}
