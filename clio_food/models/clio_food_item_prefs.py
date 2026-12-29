"""Registrera preferenser i trädet. Delas av portalen och (etapp 2) backoffice."""
from odoo import api, models

from ..lib import resolve
from ..lib.suggestions import SUGGESTIONS
from .clio_food_preference import FORM_LEVELS, FORMS, HEALTH_LEVELS, LEVELS


class ClioFoodItem(models.Model):
    _inherit = 'clio.food.item'

    @api.model
    def _tree_for(self, partner):
        """Toppnoderna med personens egna och ärvda val.

        En nod är en dict: id, name, search, own (nivå eller False), note,
        inherited ((nivå, familj) eller None), is_excluded (ärver en uteslutande
        regel), count (egna val i familjen), opens (id i familjen med val) och
        children.
        """
        items = self.search([])
        rows = {p.item_id.id: p for p in partner.food_preference_ids}
        rules = {item_id: row.level for item_id, row in rows.items()}
        parents = self._parent_map()
        nodes = {}
        for item in items:
            rule = resolve.effective_rule(item.parent_id.id, rules, parents)
            inherited = None
            if rule and rule[0] != resolve.TOLERATES:
                inherited = rule[0], self.browse(rule[1]).name
            row = rows.get(item.id)
            nodes[item.id] = {
                'id': item.id, 'name': item.name,
                'search': f'{item.name} {item.synonyms or ""}'.casefold(),
                'own': bool(row) and row.level, 'note': bool(row) and row.note or '',
                'forms': {field: bool(row) and row[field] for field, _label in FORMS},
                'inherited': inherited,
                'is_excluded': bool(inherited) and inherited[0] in resolve.EXCLUDING,
                'count': 0, 'children': [],
            }
        roots = []
        for item in items.sorted(lambda i: i.name.casefold()):
            parent = nodes.get(item.parent_id.id)
            (parent['children'] if parent else roots).append(nodes[item.id])
        for node in roots:
            self._count_choices(node)
        return roots

    @api.model
    def _suggestions(self):
        """[(namn, familj)] ur bruttolistan som inte redan finns, sorterat på namn."""
        taken = set()
        for item in self.with_context(active_test=False).search([]):
            taken.update(n.strip().casefold()
                         for n in [item.name] + (item.synonyms or '').split(','))
        found = []
        for reference, names in SUGGESTIONS.items():
            parent = self.env.ref(reference, raise_if_not_found=False)
            if parent:
                found += [(name, parent) for name in names if name.casefold() not in taken]
        return sorted(found, key=lambda pair: pair[0].casefold())

    @api.model
    def _count_choices(self, node):
        node['count'] = sum(
            self._count_choices(child) + bool(child['own']) for child in node['children'])
        return node['count']

    def _set_level(self, partner, level, note=None, confirmed=False, source='self'):
        """Sätt eller ta bort (level False) personens val för födoämnet.

        Returnerar 'saved', 'removed', 'confirm' (skyddet skulle minska och
        anroparen har inte bekräftat), 'consent' (hälsouppgift utan samtycke) eller 'refused' (Gillar och Ogillar häver
        ingen uteslutande regel längre upp).
        """
        self.ensure_one()
        if level and level not in dict(LEVELS):
            return 'refused'
        if level in HEALTH_LEVELS and not partner.sudo().food_consent_date:
            return 'consent'
        rows = partner.food_preference_ids
        row = rows.filtered(lambda p: p.item_id == self)
        rules = {p.item_id.id: p.level for p in rows}
        above = resolve.effective_rule(self.parent_id.id, rules, self._parent_map())
        is_excluded = bool(above) and above[0] in resolve.EXCLUDING
        if is_excluded and level in resolve.SOFT and level != row.level:
            return 'refused'
        if not confirmed and self._is_weakening(row.level, level, is_excluded):
            return 'confirm'
        if not level:
            row.unlink()
            return 'removed'
        values = {'level': level, 'source': source}
        if note is not None:
            values['note'] = note
        if row:
            row.write(values)
        else:
            self.env['clio.food.preference'].sudo().with_context(
                mail_create_nosubscribe=True).create(
                    dict(values, partner_id=partner.id, item_id=self.id))
        return 'saved'

    def _toggle_form(self, partner, form, note=None, source='self'):
        """Slå av eller på att en form går bra. Kräver eget val Ogillar eller Äter inte.

        Returnerar 'saved' eller 'invalid'.
        """
        self.ensure_one()
        row = partner.food_preference_ids.filtered(lambda p: p.item_id == self)
        if form not in dict(FORMS) or row.level not in FORM_LEVELS:
            return 'invalid'
        values = {form: not row[form], 'source': source}
        if note is not None:
            values['note'] = note
        row.write(values)
        return 'saved'

    @api.model
    def _is_weakening(self, old, new, is_excluded):
        """Blir skyddet svagare av att byta från old till new?"""
        if new == resolve.TOLERATES:
            return is_excluded and old != resolve.TOLERATES
        if old not in resolve.EXCLUDING:
            return False
        if new not in resolve.EXCLUDING:
            return True
        return resolve.EXCLUDING.index(new) > resolve.EXCLUDING.index(old)
