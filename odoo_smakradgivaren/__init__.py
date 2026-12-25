# -*- coding: utf-8 -*-
import logging

_logger = logging.getLogger(__name__)

LANG_CODE = 'sv_SE'
TIMEZONE = 'Europe/Stockholm'


def post_init_hook(env):
    _install_swedish(env)
    _set_internal_user_defaults(env)


def _install_swedish(env):
    """Aktivera och installera svenska (sv_SE) som systemspråk."""
    lang = env['res.lang'].with_context(active_test=False).search([('code', '=', LANG_CODE)])
    if lang and not lang.active:
        lang.active = True
    elif not lang:
        env['res.lang']._activate_lang(LANG_CODE)
    env['base.language.install'].create({
        'lang_ids': env['res.lang'].search([('code', '=', LANG_CODE)]).ids,
        'overwrite': False,
    }).lang_install()


def _set_internal_user_defaults(env):
    """Svenska och svensk tidszon på alla aktiva interna användare."""
    users = env['res.users'].search([('active', '=', True), ('share', '=', False)])
    users.mapped('partner_id').write({'lang': LANG_CODE, 'tz': TIMEZONE})
    _logger.info('odoo_smakradgivaren: svenska och %s satt på %d interna användare',
                 TIMEZONE, len(users))
