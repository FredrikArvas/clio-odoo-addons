"""Smakgrupper i portalen: skapa, bjuda in med länk, godkänna och lämna.

Portalen har ingen läsrätt på grupperna, så allt går via sudo() och varje väg
kontrollerar själv att den inloggade är värd eller medlem.
"""
import logging

from odoo import http
from odoo.addons.clio_magic_login.controllers.link_signup import LinkSignup
from odoo.http import request

_logger = logging.getLogger(__name__)

GROUP_NAME_MAX_LENGTH = 60
GROUP_KINDS = ('family', 'bookclub', 'other')


class RecoGroupPortal(LinkSignup, http.Controller):

    signup_scope = 'clio_reco_group_signup'
    signup_template = 'clio_reco_web.email_template_reco_join'
    mails_parameter = 'clio_reco_web.signup_mails'

    @http.route('/my/reco/groups', type='http', auth='user', website=True, methods=['GET'])
    def groups_page(self, saved='', **kw):
        groups = request.env['clio.reco.group'].sudo()
        me = request.env.user
        return request.render('clio_reco_web.portal_groups', {
            'page_name': 'reco',
            'me': me,
            'groups': groups.search(
                ['|', ('member_ids', 'in', me.ids), ('host_ids', 'in', me.ids)]),
            'waiting': groups.search([('pending_ids', 'in', me.ids)]),
            'saved': saved,
        })

    @http.route('/my/reco/groups/new', type='http', auth='user', website=True,
                methods=['POST'])
    def group_new(self, name='', kind='family', **post):
        name = ' '.join((name or '').split())[:GROUP_NAME_MAX_LENGTH]
        if not name or kind not in GROUP_KINDS:
            return request.redirect('/my/reco/groups?saved=invalid')
        me = request.env.user
        group = request.env['clio.reco.group'].sudo().with_context(
            mail_create_nosubscribe=True).create({
                'name': name, 'kind': kind,
                'host_ids': [(6, 0, me.ids)], 'member_ids': [(6, 0, me.ids)]})
        return request.redirect(f'/my/reco/group/{group.id}')

    @http.route('/my/reco/group/<int:group_id>', type='http', auth='user', website=True,
                methods=['GET'])
    def group_manage(self, group_id, saved='', **kw):
        group = self._hosted(group_id)
        if not group:
            return request.not_found()
        base_url = request.httprequest.host_url.rstrip('/')
        return request.render('clio_reco_web.portal_group_manage', {
            'page_name': 'reco',
            'group': group,
            'members': group.member_ids.filtered(
                lambda u: not u.reco_is_machine).sorted('name'),
            'invite_url': f'{base_url}/my/reco/join/{group._get_invite_token()}',
            'saved': saved,
        })

    @http.route('/my/reco/group/<int:group_id>/member', type='http', auth='user',
                website=True, methods=['POST'])
    def group_member(self, group_id, user_id=None, action=None, **post):
        group = self._hosted(group_id)
        if not group:
            return request.not_found()
        user = (group.member_ids | group.pending_ids).filtered(
            lambda u: str(u.id) == user_id)
        if action == 'approve' and user in group.pending_ids and user:
            group.write({'pending_ids': [(3, user.id)], 'member_ids': [(4, user.id)]})
        elif action == 'remove' and user and user not in group.host_ids:
            group.write({'pending_ids': [(3, user.id)], 'member_ids': [(3, user.id)]})
        else:
            return request.not_found()
        return request.redirect(f'/my/reco/group/{group.id}?saved=yes')

    @http.route('/my/reco/group/<int:group_id>/newlink', type='http', auth='user',
                website=True, methods=['POST'])
    def group_new_link(self, group_id, **post):
        group = self._hosted(group_id)
        if not group:
            return request.not_found()
        group.invite_token = False
        return request.redirect(f'/my/reco/group/{group.id}?saved=yes')

    @http.route('/my/reco/group/<int:group_id>/close', type='http', auth='user',
                website=True, methods=['POST'])
    def group_close(self, group_id, **post):
        group = self._hosted(group_id)
        if not group:
            return request.not_found()
        # Arkiveras, raderas inte: en administratör kan ta tillbaka gruppen.
        group.write({'active': False, 'invite_token': False, 'pending_ids': [(5,)]})
        return request.redirect('/my/reco/groups?saved=closed')

    @http.route('/my/reco/groups/leave', type='http', auth='user', website=True,
                methods=['POST'])
    def group_leave(self, group_id=None, **post):
        me = request.env.user
        group = request.env['clio.reco.group'].sudo().search(
            ['|', ('member_ids', 'in', me.ids), ('pending_ids', 'in', me.ids)]
        ).filtered(lambda g: str(g.id) == group_id)
        # En värd kan inte lämna: då skulle ingen kunna sköta gruppen.
        if not group or me in group.host_ids:
            return request.not_found()
        group.write({'pending_ids': [(3, me.id)], 'member_ids': [(3, me.id)]})
        return request.redirect('/my/reco/groups?saved=left')

    # ------------------------------------------------------------ inbjudningslänken

    @http.route('/my/reco/join/<string:token>', type='http', auth='public', website=True,
                methods=['GET', 'POST'])
    def group_join(self, token, **post):
        group = self._open_group(token)
        if not group:
            return request.not_found()
        me = request.env.user
        if me._is_public():
            return self._join_page(group, token)
        known = me in group.member_ids or me in group.pending_ids
        if request.httprequest.method == 'POST' and not known:
            group.write({'pending_ids': [(4, me.id)]})
            return request.redirect('/my/reco/groups?saved=requested')
        return self._join_page(group, token, state='member' if known else 'ask')

    @http.route('/my/reco/join/<string:token>/request', type='http', auth='public',
                website=True, methods=['POST'])
    def group_join_request(self, token, name='', email='', **post):
        group = self._open_group(token)
        if not group:
            return request.not_found()
        name, email = self._clean_signup(name, email)
        if not name or not email:
            return self._join_page(group, token, state='invalid')
        if not self._may_send_mail():
            return self._join_page(group, token, state='busy')
        try:
            self._send_join_mail(group, token, f'/my/reco/join/{token}', name, email)
        except Exception:
            _logger.exception('Mejlet för att gå med i smakgrupp %s kunde inte skickas', group.id)
            return self._join_page(group, token, state='failed')
        return self._join_page(group, token, state='sent')

    @http.route('/my/reco/join/<string:token>/confirm', type='http', auth='public',
                website=True, methods=['GET', 'POST'], readonly=False)
    def group_join_confirm(self, token, key='', adult=None, **post):
        group = self._open_group(token)
        if not group:
            return request.not_found()
        if not request.env.user._is_public():
            return request.redirect(f'/my/reco/join/{token}')
        signup = self._read_signup_key(key, group, token)
        if not signup:
            return self._join_page(group, token, state='expired')
        name, email = signup
        # Kontot skapas av ett klick, inte av att ett mejlfilter öppnar länken.
        if request.httprequest.method != 'POST':
            return self._join_page(group, token, state='confirm', key=key)
        if adult != '1':
            return self._join_page(group, token, state='confirm', key=key, underage=True)
        user = request.env['res.users']._create_portal_user(email, name=name)
        group.write({'pending_ids': [(4, user.id)]})
        self._log_in(user)
        return request.redirect('/my/reco/groups?saved=requested')

    # ------------------------------------------------------------ hjälpare

    def _hosted(self, group_id):
        """Gruppen om den inloggade är värd för den, annars None."""
        group = request.env['clio.reco.group'].sudo().browse(group_id).exists()
        return group if group and group.active and request.env.user in group.host_ids else None

    def _open_group(self, token):
        return request.env['clio.reco.group'].sudo().search(
            [('invite_token', '=', token), ('active', '=', True)], limit=1)

    def _join_page(self, group, token, state='form', key=None, underage=False):
        return request.render('clio_reco_web.portal_group_join', {
            'page_name': 'reco', 'group': group, 'token': token,
            'state': state, 'key': key, 'underage': underage,
        })
