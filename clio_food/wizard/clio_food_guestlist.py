from odoo import api, fields, models
from odoo.exceptions import UserError

from ..lib import resolve
from ..models.clio_food_preference import LEVELS


class ClioFoodGuestlist(models.TransientModel):
    _name = 'clio.food.guestlist'
    _description = 'Gästlista: vad kan jag servera?'

    partner_ids = fields.Many2many('res.partner', string='Gäster')
    state = fields.Selection([('draft', 'Val'), ('done', 'Resultat')], default='draft')
    excluded_ids = fields.One2many(
        'clio.food.guestlist.line', 'guestlist_id', domain=[('section', '=', 'excluded')])
    avoid_ids = fields.One2many(
        'clio.food.guestlist.line', 'guestlist_id', domain=[('section', '=', 'avoid')])
    like_ids = fields.One2many(
        'clio.food.guestlist.line', 'guestlist_id', domain=[('section', '=', 'like')])
    unknown_ids = fields.Many2many(
        'res.partner', 'clio_food_guestlist_unknown_rel', 'guestlist_id', 'partner_id',
        string='Vet inget om')
    unknown_count = fields.Integer(compute='_compute_unknown_count')

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if self.env.context.get('active_model') == 'res.partner':
            values['partner_ids'] = [(6, 0, self.env.context.get('active_ids', []))]
        return values

    @api.depends('unknown_ids')
    def _compute_unknown_count(self):
        for rec in self:
            rec.unknown_count = len(rec.unknown_ids)

    def action_run(self):
        self.ensure_one()
        if not self.partner_ids:
            raise UserError('Välj minst en gäst.')
        self.env['clio.food.guestlist.line'].search([('guestlist_id', '=', self.id)]).unlink()
        self.env['clio.food.guestlist.line'].create(self._line_values())
        self.unknown_ids = self.partner_ids.filtered(lambda p: not p.food_confirmed_date)
        self.state = 'done'
        return self._reopen()

    def action_back(self):
        self.ensure_one()
        self.state = 'draft'
        return self._reopen()

    def _reopen(self):
        return {
            'type': 'ir.actions.act_window', 'name': 'Gästlista', 'res_model': self._name,
            'res_id': self.id, 'view_mode': 'form', 'target': 'new',
        }

    def _line_values(self):
        items = self.env['clio.food.item']
        guest_rules = {
            partner: {p.item_id.id: p.level for p in partner.food_preference_ids}
            for partner in self.partner_ids
        }
        labels = dict(LEVELS)
        values = []
        for row in resolve.summarize(guest_rules, items._parent_map()):
            guests = []
            for partner, level, skip in row['guests']:
                text = f'{partner.name} ({labels[level].lower()}'
                if skip:
                    text += '; tål ' + ', '.join(items.browse(skip).mapped('name'))
                note = partner.food_preference_ids.filtered(
                    lambda p: p.item_id.id == row['item_id']).note
                if note:
                    text += f'; {note}'
                guests.append(text + ')')
            values.append({
                'guestlist_id': self.id,
                'section': row['section'],
                'item_id': row['item_id'],
                'guests': ', '.join(guests),
            })
        return values


class ClioFoodGuestlistLine(models.TransientModel):
    _name = 'clio.food.guestlist.line'
    _description = 'Gästlista: rad'
    _order = 'item_id'

    guestlist_id = fields.Many2one('clio.food.guestlist', required=True, ondelete='cascade')
    section = fields.Selection(
        [('excluded', 'Får inte serveras'), ('avoid', 'Undvik helst'), ('like', 'Gillar')],
        required=True)
    item_id = fields.Many2one('clio.food.item', string='Födoämne', required=True)
    guests = fields.Char(string='Gäster')
