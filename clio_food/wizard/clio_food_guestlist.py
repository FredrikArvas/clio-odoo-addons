from odoo import api, fields, models
from odoo.exceptions import UserError

from ..lib import resolve
from ..models.clio_food_preference import LEVELS


class ClioFoodGuestlist(models.TransientModel):
    _name = 'clio.food.guestlist'
    _description = 'Gästlista: vad kan jag servera?'

    circle_id = fields.Many2one('clio.food.circle', string='Sällskap')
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

    @api.onchange('circle_id')
    def _onchange_circle_id(self):
        if self.circle_id:
            self.partner_ids = self.circle_id.membership_ids.filtered(
                lambda m: not m.is_pending).partner_id

    @api.depends('unknown_ids')
    def _compute_unknown_count(self):
        for rec in self:
            rec.unknown_count = len(rec.unknown_ids)

    def action_run(self):
        self.ensure_one()
        if not self.partner_ids:
            raise UserError('Välj minst en gäst.')
        self.env['clio.food.guestlist.line'].search([('guestlist_id', '=', self.id)]).unlink()
        self.env['clio.food.guestlist.line'].create(
            [dict(values, guestlist_id=self.id)
             for values in self._summary_values(self.partner_ids)])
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
            'type': 'ir.actions.act_window', 'name': 'Gästlista', 'res_model': self._name,
            'res_id': self.id, 'view_mode': 'form', 'target': 'new',
        }

    @api.model
    def _summary_values(self, partners, with_levels=False):
        """Raderna för en grupp gäster. Används av wizarden och portalen."""
        items = self.env['clio.food.item']
        guest_rules = {
            partner: {p.item_id.id: p.level for p in partner.food_preference_ids}
            for partner in partners
        }
        labels = dict(LEVELS)
        values = []
        # with_levels lägger till 'guest_list' [(text, nivå)] för den som färgsätter.
        for row in resolve.summarize(guest_rules, items._parent_map()):
            guests = []
            for partner, level, skip in row['guests']:
                text = f'{partner.name} ({labels[level].lower()}'
                if skip:
                    text += '; tål ' + ', '.join(items.browse(skip).mapped('name'))
                preference = partner.food_preference_ids.filtered(
                    lambda p: p.item_id.id == row['item_id'])
                for extra in (preference._forms_text(), preference.note):
                    if extra:
                        text += f'; {extra}'
                guests.append((text + ')', level))
            value = {
                'section': row['section'],
                'item_id': row['item_id'],
                'guests': ', '.join(text for text, _level in guests),
            }
            if with_levels:
                value['guest_list'] = guests
            values.append(value)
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
