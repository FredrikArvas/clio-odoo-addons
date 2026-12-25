from odoo import fields, models

LEVELS = [
    ('allergy', 'Allergi'),
    ('intolerance', 'Intolerans'),
    ('avoid', 'Äter inte'),
    ('dislike', 'Ogillar'),
    ('ok', 'Tål (undantag)'),
    ('like', 'Gillar'),
]

SOURCES = [
    ('self', 'Personen själv'),
    ('parent', 'Förälder'),
    ('relative', 'Partner eller anhörig'),
    ('assumed', 'Eget antagande'),
]


class ClioFoodPreference(models.Model):
    _name = 'clio.food.preference'
    _description = 'Matpreferens'
    _inherit = ['mail.thread']
    _order = 'partner_id, item_id'
    _rec_name = 'item_id'

    partner_id = fields.Many2one(
        'res.partner', string='Person', required=True, index=True,
        ondelete='cascade', tracking=True)
    item_id = fields.Many2one(
        'clio.food.item', string='Födoämne', required=True, index=True,
        ondelete='restrict', tracking=True)
    level = fields.Selection(LEVELS, string='Nivå', required=True, tracking=True)
    source = fields.Selection(SOURCES, string='Källa', default='self', tracking=True)
    note = fields.Char(string='Anteckning', tracking=True)

    _partner_item_uniq = models.Constraint(
        'UNIQUE(partner_id, item_id)',
        'Personen har redan en rad för det födoämnet. Ändra den i stället.')
