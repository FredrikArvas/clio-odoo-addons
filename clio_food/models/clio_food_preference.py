from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

LEVELS = [
    ('allergy', 'Allergi'),
    ('intolerance', 'Intolerans'),
    ('avoid', 'Äter inte'),
    ('dislike', 'Ogillar'),
    ('neutral', 'Neutral'),
    ('ok', 'Tål (undantag)'),
    ('like', 'Gillar'),
]

# Former i vilka något man inte vill ha ändå går bra: (fält, text efter "går bra").
FORMS = [('ok_blended', 'mixad'), ('ok_flour', 'som mjöl')]
# Bara för smak och val. En allergi eller intolerans får inga undantag för form.
FORM_LEVELS = ('dislike', 'avoid')
NO_FORMS = {field: False for field, _label in FORMS}

# Uppgifter om hälsa (GDPR art. 9) kräver personens eget samtycke.
HEALTH_LEVELS = ('allergy', 'intolerance')
CONSENT_VERSION = '2026-12-28'
CONSENT_MISSING = ('Personen har inte sagt ja till att hälsouppgifter sparas. '
                   'Bara personen själv kan göra det, på Min matlista.')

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
    ok_blended = fields.Boolean(string='Går bra mixad', tracking=True)
    ok_flour = fields.Boolean(string='Går bra som mjöl', tracking=True)
    note = fields.Char(string='Anteckning', tracking=True)

    _partner_item_uniq = models.Constraint(
        'UNIQUE(partner_id, item_id)',
        'Personen har redan en rad för det födoämnet. Ändra den i stället.')

    # Kontrollen sitter i create/write och inte i en constraint: en constraint kör
    # alltid som sudo. Systemets egna flyttar i trädet (sudo) ska få gå igenom,
    # och portalen går via _set_level, som har samma kontroll.
    @api.model_create_multi
    def create(self, vals_list):
        vals_list = [self._without_forms(vals) for vals in vals_list]
        records = super().create(vals_list)
        if not self.env.su:
            records._check_health_consent()
        return records

    def write(self, vals):
        vals = self._without_forms(vals)
        result = super().write(vals)
        if not self.env.su and {'level', 'partner_id', 'item_id'} & set(vals):
            self._check_health_consent()
        return result

    @api.model
    def _without_forms(self, vals):
        """Byter raden till en nivå utan former släpps de gamla valen."""
        if 'level' in vals and vals['level'] not in FORM_LEVELS:
            return dict(vals, **NO_FORMS)
        return vals

    @api.constrains('level', 'ok_blended', 'ok_flour')
    def _check_forms(self):
        for rec in self:
            if rec.level not in FORM_LEVELS and any(rec[field] for field, _label in FORMS):
                raise ValidationError('"Går bra" kan bara anges för Ogillar och Äter inte.')

    def _forms_text(self):
        """Till exempel 'går bra mixad eller som mjöl', tomt utan val."""
        self.ensure_one()
        chosen = [label for field, label in FORMS if self[field]]
        return chosen and 'går bra ' + ' eller '.join(chosen) or ''

    def _check_health_consent(self):
        health = self.filtered(lambda p: p.level in HEALTH_LEVELS)
        if health.partner_id.sudo().filtered(lambda p: not p.food_consent_date):
            raise UserError(CONSENT_MISSING)
