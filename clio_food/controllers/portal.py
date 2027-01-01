"""Var och en sköter sin egen matlista på /my/food.

Portalanvändare har ingen läs- eller skrivrätt på modellerna. Allt går genom
de här rutterna, som använder sudo() men alltid begränsar till den inloggades
egen kontakt. Kontaktens id tas aldrig från anropet.
"""
from odoo import http
from odoo.http import request

from ..models.clio_food_preference import HEALTH_LEVELS, LEVELS

NOTE_MAX_LENGTH = 200
NAME_MAX_LENGTH = 60


class FoodPortal(http.Controller):

    @http.route('/my/food', type='http', auth='user', website=True, methods=['GET'])
    def food_page(self, **kw):
        return request.render('clio_food.portal_food', self._food_values(self._own_partner()))

    @http.route('/my/food/profile', type='http', auth='user', website=True, methods=['GET'])
    def food_profile(self, **kw):
        """Inställningarna: samtycket, delningen med sällskap och borttagningen."""
        partner = self._own_partner()
        return request.render('clio_food.portal_food_profile', {
            'page_name': 'food',
            'is_profile': True,
            'consent_date': partner.food_consent_date,
            'memberships': self._memberships(partner),
            'saved': request.params.get('saved'),
        })

    def _food_values(self, partner, ask=None, focus=None, message=None):
        Item = request.env['clio.food.item'].sudo()
        items = Item.search([])
        # Familjerna ovanför det man just rörde ska vara öppna.
        focused = Item.browse(focus).exists() if focus else Item
        return {
            'tree': Item._tree_for(partner),
            'suggestions': Item._suggestions(),
            'open_ids': {int(i) for i in (focused.parent_path or '').split('/')[:-2]},
            'ask': ask,
            'page_name': 'food',
            # Neutrala val syns i trädet men skulle skymma resten i listan överst.
            'preferences': partner.food_preference_ids.filtered(
                lambda p: p.level != 'neutral').sorted(lambda p: p.item_id.complete_name),
            'confirmed_date': partner.food_confirmed_date,
            'consent_date': partner.food_consent_date,
            'items': items,
            'levels': LEVELS,
            'level_labels': dict(LEVELS),
            'partner': partner,
            'memberships': self._memberships(partner),
            'hosted': self._hosted_circles(partner),
            'saved': message or request.params.get('saved'),
        }

    @http.route('/my/food/set', type='http', auth='user', website=True, methods=['POST'])
    def food_set(self, item_id=None, level=None, note=None, confirmed=None, origin=None,
                 toggle_form=None, **post):
        item = request.env['clio.food.item'].sudo().browse(self._to_int(item_id)).exists()
        if item and toggle_form:
            return self._toggle(item, toggle_form, note)
        # Utan nivå i anropet görs inget: tom nivå betyder ta bort.
        if not item or level is None:
            return request.redirect('/my/food?saved=invalid')
        return self._apply(item, level, note, confirmed == '1',
                           'list' if origin == 'list' else 'tree')

    @http.route('/my/food/add', type='http', auth='user', website=True, methods=['POST'])
    def food_add(self, item_id=None, level=None, new_name='', parent_id=None, **post):
        # Nivån kontrolleras först, så att ett ofullständigt formulär inte skapar födoämnen.
        if level not in dict(LEVELS):
            return request.redirect('/my/food?saved=invalid')
        # Före skapandet, så att ett nekat val inte lämnar ett nytt födoämne efter sig.
        if level in HEALTH_LEVELS and not self._own_partner().food_consent_date:
            return request.redirect('/my/food?saved=consent')
        new_name = ' '.join((new_name or '').split())[:NAME_MAX_LENGTH]
        item = (self._find_or_create_item(new_name, self._to_int(parent_id)) if new_name
                else request.env['clio.food.item'].sudo().browse(self._to_int(item_id)).exists())
        if not item or not item.active:
            return request.redirect('/my/food?saved=invalid')
        return self._apply(item, level, None, False, 'tree')

    def _toggle(self, item, form, note):
        partner = self._own_partner()
        if note is not None:
            note = note.strip()[:NOTE_MAX_LENGTH]
        result = item._toggle_form(partner, form, note=note)
        return request.render('clio_food.portal_food', self._food_values(
            partner, focus=item.id, message=result))

    def _apply(self, item, level, note, confirmed, origin):
        """Spara valet och rita sidan direkt, så att inget om mat hamnar i adressen."""
        partner = self._own_partner()
        if note is not None:
            note = note.strip()[:NOTE_MAX_LENGTH]
        result = item._set_level(partner, level or False, note=note, confirmed=confirmed)
        ask = None
        if result == 'confirm':
            row = partner.food_preference_ids.filtered(lambda p: p.item_id == item)
            ask = {'item_id': item.id, 'name': item.name, 'level': level or '',
                   'note': row.note or '' if note is None else note,
                   'origin': origin if item.active else 'list'}
        return request.render('clio_food.portal_food', self._food_values(
            partner, ask=ask, focus=item.id,
            message={'refused': 'refused', 'confirm': None, 'consent': 'consent'}.get(result, 'saved')))

    @http.route('/my/food/confirm', type='http', auth='user', website=True, methods=['POST'])
    def food_confirm(self, **post):
        partner = self._own_partner()
        if not partner.food_consent_date:
            return request.redirect('/my/food?saved=consent')
        partner.action_food_confirm()
        return request.redirect('/my/food?saved=confirmed')

    @http.route('/my/food/consent', type='http', auth='user', website=True, methods=['POST'])
    def food_consent(self, accept=None, **post):
        if accept != '1':
            return request.redirect('/my/food?saved=consent')
        self._own_partner()._food_give_consent()
        return request.redirect('/my/food?saved=consented')

    @http.route('/my/food/consent/withdraw', type='http', auth='user', website=True,
                methods=['POST'])
    def food_consent_withdraw(self, **post):
        self._own_partner()._food_withdraw_consent()
        return request.redirect('/my/food/profile?saved=withdrawn')

    @http.route('/my/food/privacy', type='http', auth='public', website=True, methods=['GET'])
    def food_privacy(self, **kw):
        return request.render('clio_food.portal_food_privacy', {'page_name': 'food'})

    @http.route('/my/food/clear', type='http', auth='user', website=True, methods=['POST'])
    def food_clear(self, **post):
        self._own_partner().action_food_clear()
        return request.redirect('/my/food/profile?saved=cleared')

    @http.route('/my/food/circle/share', type='http', auth='user', website=True, methods=['POST'])
    def food_share(self, membership_id=None, share=None, **post):
        membership = self._memberships(self._own_partner()).filtered(
            lambda m: m.id == self._to_int(membership_id))
        if not membership or membership.is_pending:
            return request.not_found()
        is_shared = share == '1'
        membership.write({'is_shared': is_shared} if is_shared
                         else {'is_shared': False, 'shared_date': False})
        return request.redirect('/my/food/profile?saved=sharing')

    @http.route('/my/food/circle/<int:circle_id>', type='http', auth='user', website=True,
                methods=['GET'])
    def food_circle(self, circle_id, **kw):
        partner = self._own_partner()
        circle = request.env['clio.food.circle'].sudo().browse(circle_id).exists()
        if not circle or not circle._can_view_lists(partner):
            return request.not_found()
        approved = circle.membership_ids.filtered(lambda m: not m.is_pending)
        shared = approved.filtered('is_shared').partner_id
        unconfirmed = shared.filtered(lambda p: not p.food_confirmed_date)
        others = approved.partner_id - shared
        is_host = partner in circle.host_ids
        rows = request.env['clio.food.guestlist'].sudo()._summary_values(shared, with_levels=True)
        items = request.env['clio.food.item'].sudo()
        return request.render('clio_food.portal_food_circle', {
            'page_name': 'food',
            'circle': circle,
            'sections': [
                (title, sorted(((items.browse(r['item_id']).name, r['guest_list'])
                                for r in rows if r['section'] == key),
                               key=lambda row: row[0].casefold()))
                for key, title in (('excluded', 'Får inte serveras'),
                                   ('avoid', 'Undvik helst'))
            ],
            'like_tree': self._like_tree(items, [r for r in rows if r['section'] == 'like']),
            'like_count': sum(r['section'] == 'like' for r in rows),
            'unconfirmed': unconfirmed.mapped('name'),
            # Namnen på dem som inte delar känner bara värden till.
            'silent_names': others.mapped('name') if is_host else [],
            'silent_count': len(others),
        })

    @staticmethod
    def _like_tree(items, rows):
        """Det gästerna gillar, ordnat efter födoämnesträdet.

        En nod är {'name', 'guests', 'children'}. Familjerna ovanför tas med som
        rubriker även när ingen gillar hela familjen.
        """
        parents = items._parent_map()
        nodes, roots = {}, []
        for row in rows:
            chain, current = [], row['item_id']
            while current:
                chain.append(current)
                current = parents.get(current)
            siblings = roots
            for item_id in reversed(chain):
                if item_id not in nodes:
                    nodes[item_id] = {
                        'name': items.browse(item_id).name, 'guests': [], 'children': []}
                    siblings.append(nodes[item_id])
                siblings = nodes[item_id]['children']
            nodes[row['item_id']]['guests'] = row['guest_list']
        for siblings in [roots] + [node['children'] for node in nodes.values()]:
            siblings.sort(key=lambda node: node['name'].casefold())
        return roots

    def _memberships(self, partner):
        return request.env['clio.food.membership'].sudo().search(
            [('partner_id', '=', partner.id), ('circle_id.active', '=', True)])

    def _hosted_circles(self, partner):
        return request.env['clio.food.circle'].sudo().search([('host_ids', 'in', partner.ids)])

    def _find_or_create_item(self, name, parent_id):
        """Ett befintligt födoämne används hellre än att en dubblett skapas."""
        Item = request.env['clio.food.item'].sudo()
        existing = Item._find_by_name(name)
        if existing:
            return existing
        parent = Item.browse(parent_id).exists()
        if not parent:
            # Ett förslag ur bruttolistan har en given familj.
            for suggestion, family in Item._suggestions():
                if suggestion.casefold() == name.casefold():
                    name, parent = suggestion, family
        return Item.with_context(mail_create_nosubscribe=True).create({
            'name': name, 'parent_id': parent.id, 'is_user_added': True,
            'allergen': parent.allergen,
        })

    def _own_partner(self):
        return request.env.user.partner_id.sudo()

    @staticmethod
    def _to_int(value):
        try:
            return int(value)
        except (TypeError, ValueError):
            return 0
