"""Ordna om födoämnesträdet i en befintlig databas utan att skydd försvinner."""
import logging

from odoo import api, models

from ..lib import resolve, tree
from .clio_food_preference import FORMS

_logger = logging.getLogger(__name__)

# Strängast först: avgör vilken rad som vinner när två födoämnen slås ihop.
STRICTNESS = ('allergy', 'intolerance', 'avoid', 'dislike', 'like', 'neutral', 'ok')


class ClioFoodItem(models.Model):
    _inherit = 'clio.food.item'

    @api.model
    def _by_reference(self, reference):
        """Födoämnet för ett xml-id eller ett namn i gemener, även arkiverat."""
        if '.' in reference:
            return self.env.ref(reference, raise_if_not_found=False) or self.browse()
        items = self.with_context(active_test=False).search([])
        return items.filtered(lambda i: i.name.strip().casefold() == reference)[:1]

    @api.model
    def _arrange_tree(self):
        """Lägg in huvudgrupperna enligt lib/tree.py. Kan köras flera gånger."""
        items = self.with_context(tracking_disable=True, mail_create_nolog=True)
        for parent_reference, children in tree.PLACEMENTS:
            parent = items._by_reference(parent_reference)
            for reference in children:
                child = items._by_reference(reference)
                if parent and child and not child.parent_id:
                    child.parent_id = parent
        for reference, old_reference, new_reference in tree.MOVES:
            child = items._by_reference(reference)
            new_parent = items._by_reference(new_reference)
            if child and new_parent and child.parent_id == items._by_reference(old_reference):
                child._move_keeping_rules(new_parent)
        for duplicate_reference, target_reference in tree.MERGES:
            duplicate = items._by_reference(duplicate_reference)
            target = items._by_reference(target_reference)
            if duplicate and target and duplicate != target and duplicate.active:
                duplicate._merge_into(target)
        for current, new_name in tree.RENAMES:
            item = items._by_reference(current)
            taken = items._by_reference(new_name.casefold())
            if item and (not taken or taken == item):
                item.name = new_name

    def _rules_by_partner(self):
        """{partner: {item_id: rad}} för alla som har preferenser."""
        found = {}
        for preference in self.env['clio.food.preference'].sudo().search([]):
            found.setdefault(preference.partner_id, {})[preference.item_id.id] = preference
        return found

    def _move_keeping_rules(self, new_parent):
        """Byt förälder. Ärvda regler som annars försvinner blir egna rader."""
        self.ensure_one()
        by_partner = self._rules_by_partner()
        levels = {partner: {item_id: row.level for item_id, row in rows.items()}
                  for partner, rows in by_partner.items()}
        parents = self._parent_map()
        before = {partner: resolve.effective_rule(self.id, rules, parents)
                  for partner, rules in levels.items()}
        self.parent_id = new_parent
        parents = self._parent_map()
        Preference = self.env['clio.food.preference'].sudo().with_context(
            tracking_disable=True, mail_create_nolog=True)
        for partner, rule in before.items():
            after = resolve.effective_rule(self.id, levels[partner], parents)
            if rule and (not after or after[0] != rule[0]):
                source = by_partner[partner][rule[1]]
                Preference.create({
                    'partner_id': partner.id, 'item_id': self.id, 'level': rule[0],
                    'source': source.source, 'note': source.note,
                    **{field: source[field] for field, _label in FORMS}})

    def _merge_into(self, target):
        """Flytta preferenserna till target och arkivera dubbletten."""
        self.ensure_one()
        for partner, rows in self._rules_by_partner().items():
            mine, theirs = rows.get(self.id), rows.get(target.id)
            if not mine:
                continue
            mine = mine.with_context(tracking_disable=True)
            if not theirs:
                mine.item_id = target
                continue
            if STRICTNESS.index(mine.level) < STRICTNESS.index(theirs.level):
                theirs.with_context(tracking_disable=True).write({
                    'level': mine.level,
                    **{field: mine[field] for field, _label in FORMS}})
            elif mine.level == theirs.level:
                # Samma nivå: bara former som går bra enligt båda raderna blir kvar.
                theirs.with_context(tracking_disable=True).write(
                    {field: mine[field] and theirs[field] for field, _label in FORMS})
            mine.unlink()
        self.child_ids.parent_id = target
        self.active = False
        _logger.info('Födoämnet %s slogs ihop med %s', self.name, target.name)
