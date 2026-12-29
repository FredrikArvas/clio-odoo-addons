"""Registrera preferenser i backoffice: en nivå i trädet i taget.

Reglerna finns i ``clio.food.item`` (``_tree_for`` och ``_set_level``) och är
desamma som i portalen. Guiden visar och anropar, den avgör inget själv.
"""
from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from ..models.clio_food_preference import CONSENT_MISSING, LEVELS, SOURCES

# 'Personen själv' går inte att välja: guiden fylls i av någon annan.
GUIDE_SOURCES = [source for source in SOURCES if source[0] != 'self']


class ClioFoodGuide(models.TransientModel):
    _name = 'clio.food.guide'
    _description = 'Registrera preferenser'

    partner_id = fields.Many2one('res.partner', string='Person', required=True, readonly=True)
    source = fields.Selection(GUIDE_SOURCES, string='Uppgifterna kommer från')
    node_id = fields.Many2one('clio.food.item', string='Grupp', readonly=True)
    next_node_id = fields.Many2one('clio.food.item', compute='_compute_next_node_id')
    line_ids = fields.One2many('clio.food.guide.line', 'guide_id', string='Födoämnen')

    @api.depends('partner_id')
    def _compute_display_name(self):
        for guide in self:
            guide.display_name = 'Registrera preferenser'

    @api.depends('node_id')
    def _compute_next_node_id(self):
        for guide in self:
            siblings = guide.env['clio.food.item']
            if guide.node_id:
                siblings = siblings.search(
                    [('parent_id', '=', guide.node_id.parent_id.id)]
                ).filtered(
                    lambda i: i.child_ids or i == guide.node_id
                ).sorted(lambda i: i.name.casefold())
            ids = siblings.ids
            position = ids.index(guide.node_id.id) + 1 if guide.node_id.id in ids else len(ids)
            guide.next_node_id = siblings[position:position + 1]

    @api.model
    def _open(self, partner):
        partner._check_food_visible()
        guide = self.create({'partner_id': partner.id})
        guide._fill()
        return {
            'type': 'ir.actions.act_window', 'name': 'Registrera preferenser',
            'res_model': self._name, 'res_id': guide.id,
            'views': [(False, 'form')], 'target': 'current',
        }

    def _fill(self, asking=None):
        """Bygg raderna för nivån. ``asking`` är (item_id, ny nivå) som väntar på ett ja."""
        self.ensure_one()
        # Delningen kan ha dragits tillbaka sedan guiden öppnades.
        self.partner_id._check_food_visible()
        nodes = self.env['clio.food.item']._tree_for(self.partner_id)
        if self.node_id:
            node = self._find_node(nodes, self.node_id.id)
            nodes = [node] + node['children'] if node else []
        commands = [Command.clear()]
        commands += [Command.create(self._line_values(node, asking)) for node in nodes]
        self.line_ids = commands

    @api.model
    def _find_node(self, nodes, item_id):
        for node in nodes:
            found = node if node['id'] == item_id else self._find_node(node['children'], item_id)
            if found:
                return found
        return None

    def _line_values(self, node, asking):
        is_heading = node['id'] == self.node_id.id
        inherited = node['inherited']
        values = {
            'item_id': node['id'],
            'name': f"Hela gruppen {node['name']}" if is_heading else node['name'],
            'own': node['own'], 'note': node['note'], **node['forms'],
            'inherited': inherited and f'Ärvt: {dict(LEVELS)[inherited[0]]} ({inherited[1]})',
            'is_excluded': node['is_excluded'],
            'choice_count': node['count'],
            'can_open': bool(node['children']) and not is_heading,
        }
        if asking and asking[0] == node['id']:
            values.update(ask_level=asking[1], question=self._question(node, asking[1]))
        return values

    def _question(self, node, level):
        change = f'ändra till {dict(LEVELS)[level]}' if level else 'ta bort'
        question = f"{node['name']}: skyddet blir svagare. Vill du {change}?"
        row = self.partner_id.food_preference_ids.filtered(
            lambda p: p.item_id.id == node['id'])
        if row.source == 'self':
            question += ' Uppgiften kommer från personen själv.'
        return question

    def _set(self, item, level, confirmed=False):
        self.ensure_one()
        if not self.source:
            raise UserError('Välj först var uppgifterna kommer från.')
        self.partner_id._check_food_visible()
        result = item._set_level(
            self.partner_id, level, confirmed=confirmed, source=self.source)
        if result == 'consent':
            raise UserError(CONSENT_MISSING)
        self._fill(asking=(item.id, level) if result == 'confirm' else None)

    def _toggle_form(self, item, form):
        self.ensure_one()
        if not self.source:
            raise UserError('Välj först var uppgifterna kommer från.')
        self.partner_id._check_food_visible()
        if item._toggle_form(self.partner_id, form, source=self.source) != 'saved':
            raise UserError('"Går bra" kan bara anges för Ogillar och Äter inte.')
        self._fill()

    def _go_to(self, node):
        self.ensure_one()
        self.node_id = node
        self._fill()

    def action_up(self):
        self._go_to(self.node_id.parent_id)

    def action_next(self):
        self._go_to(self.next_node_id)


class ClioFoodGuideLine(models.TransientModel):
    _name = 'clio.food.guide.line'
    _description = 'Rad i Registrera preferenser'

    guide_id = fields.Many2one('clio.food.guide', required=True, ondelete='cascade')
    item_id = fields.Many2one('clio.food.item', required=True, readonly=True, ondelete='cascade')
    name = fields.Char(readonly=True)
    own = fields.Selection(LEVELS, string='Val', readonly=True)
    note = fields.Char(string='Anteckning', readonly=True)
    ok_blended = fields.Boolean(readonly=True)
    ok_flour = fields.Boolean(readonly=True)
    inherited = fields.Char(string='Ärvt', readonly=True)
    is_excluded = fields.Boolean(readonly=True)
    choice_count = fields.Integer(readonly=True)
    can_open = fields.Boolean(readonly=True)
    ask_level = fields.Char(readonly=True)
    question = fields.Char(readonly=True)

    def action_set(self):
        """Klick på en nivå. Klick på den valda nivån tar bort valet."""
        self.ensure_one()
        level = self.env.context.get('food_level')
        if level not in dict(LEVELS):
            raise UserError('Okänd nivå.')
        self.guide_id._set(self.item_id, False if level == self.own else level)

    def action_toggle_form(self):
        self.ensure_one()
        self.guide_id._toggle_form(self.item_id, self.env.context.get('food_form'))

    def action_confirm(self):
        self.ensure_one()
        if self.question:
            # En tom Char läses som False, vilket också betyder "ta bort".
            self.guide_id._set(self.item_id, self.ask_level or False, confirmed=True)

    def action_cancel(self):
        self.guide_id._fill()

    def action_open(self):
        self.guide_id._go_to(self.item_id)
