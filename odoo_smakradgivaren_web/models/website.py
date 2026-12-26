import base64

from odoo import api, models
from odoo.tools import file_open

LANG_CODE = 'sv_SE'
SITE_NAME = 'Smakrådgivaren'
SERVICES_URL = '/my'
LOGO_PATH = 'clio_reco_web/static/src/img/portal_reco.svg'
# Delar av Odoos sidhuvud med platshållare som inte hör hemma i en familjetjänst
HIDDEN_HEADER_VIEWS = (
    'website.header_text_element',       # telefonnumret 555-555-5556
    'website.header_call_to_action',     # knappen "Kontakta oss"
    'website.header_call_to_action_large',
    'website.header_call_to_action_sidebar',
    'website.header_call_to_action_stretched',
    'website.header_search_box',
)


class Website(models.Model):
    _inherit = 'website'

    @api.model
    def _setup_smakradgivaren(self):
        """Körs vid varje installation och uppgradering så att alla databaser blir lika."""
        website = self.env.ref('website.default_website')
        lang = self.env['res.lang']._activate_lang(LANG_CODE)
        with file_open(LOGO_PATH, 'rb') as logo_file:
            logo = base64.b64encode(logo_file.read())
        # Fliktiteln på startsidan hämtas från sidans namn
        self.env['website.page'].search(
            [('url', '=', '/'), ('website_id', 'in', [website.id, False])]).name = 'Start'
        website.write({
            'logo': logo,
            'name': SITE_NAME,
            'language_ids': [(6, 0, lang.ids)],
            'default_lang_id': lang.id,
            # Familjetjänst: konton skapas bara på inbjudan
            'auth_signup_uninvited': 'b2b',
        })
        website._setup_smakradgivaren_menu()
        website._hide_placeholder_header()

    def _hide_placeholder_header(self):
        self.ensure_one()
        site = self.with_context(website_id=self.id)
        for key in HIDDEN_HEADER_VIEWS:
            view = site.viewref(key, raise_if_not_found=False)
            if view and view.active:
                view.with_context(website_id=self.id).active = False

    def _setup_smakradgivaren_menu(self):
        self.ensure_one()
        menus = self.env['website.menu'].search([('website_id', '=', self.id)])
        menus.filtered(lambda menu: menu.url == '/contactus').unlink()
        home = menus.exists().filtered(lambda menu: menu.url == '/')
        home.with_context(lang=LANG_CODE).name = 'Start'
        if not menus.exists().filtered(lambda menu: menu.url == SERVICES_URL):
            self.env['website.menu'].create({
                'name': 'Mina tjänster',
                'url': SERVICES_URL,
                'website_id': self.id,
                'parent_id': self.menu_id.id,
                'sequence': 20,
            })
