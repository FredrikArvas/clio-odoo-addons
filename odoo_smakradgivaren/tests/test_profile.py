from odoo.tests.common import TransactionCase, tagged

from odoo.addons.odoo_smakradgivaren import (LANG_CODE, TIMEZONE, post_init_hook,
                                             _set_internal_user_defaults)


@tagged('post_install', '-at_install')
class TestSmakradgivarenProfile(TransactionCase):

    def test_dependencies_installed(self):
        modules = self.env['ir.module.module'].search([('name', 'in', ['clio_reco', 'clio_media', 'clio_food'])])
        self.assertEqual(set(modules.mapped('state')), {'installed'})

    def test_swedish_active_after_hook(self):
        post_init_hook(self.env)
        lang = self.env['res.lang'].search([('code', '=', LANG_CODE)])
        self.assertTrue(lang.active)

    def test_internal_users_get_swedish_and_timezone(self):
        user = self.env['res.users'].create({
            'name': 'Profiltest intern', 'login': 'profiltest.intern',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id])],
        })
        _set_internal_user_defaults(self.env)
        self.assertEqual(user.lang, LANG_CODE)
        self.assertEqual(user.tz, TIMEZONE)

    def test_portal_users_are_left_alone(self):
        portal = self.env['res.users'].create({
            'name': 'Profiltest portal', 'login': 'profiltest.portal', 'tz': 'UTC',
            'group_ids': [(6, 0, [self.env.ref('base.group_portal').id])],
        })
        _set_internal_user_defaults(self.env)
        self.assertEqual(portal.tz, 'UTC')
