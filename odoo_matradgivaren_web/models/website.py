import base64

from odoo import api, models
from odoo.tools import file_open

LANG_CODE = 'sv_SE'
SITE_NAME = 'Matrådgivaren'
# Menyn för inloggade. Besökare ser ingen av dem.
MEMBER_MENU = (
    # Samma post som i Mediarådgivaren: sidan med alla korten.
    ('Mina tjänster', '/my', 10),
    ('Matlista', '/my/food', 20),
    ('Recept', '/my/recipes', 30),
    ('Sällskap', '/my/food/circles', 40),
    ('Måltider', '/my/occasions', 50),
)
# Odoos och tidigare versioners poster. Loggan leder redan hem.
REMOVED_MENU_URLS = ('/', '/contactus')
LOGO_PATH = 'clio_food/static/src/img/portal_food.svg'
# Delar av Odoos sidhuvud med platshållare som inte hör hemma i tjänsten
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
    def _setup_matradgivaren(self):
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
            # Konton skapas bara på inbjudan
            'auth_signup_uninvited': 'b2b',
        })
        website._setup_matradgivaren_menu()
        website._hide_placeholder_header()

    def _hide_placeholder_header(self):
        self.ensure_one()
        site = self.with_context(website_id=self.id)
        for key in HIDDEN_HEADER_VIEWS:
            view = site.viewref(key, raise_if_not_found=False)
            if view and view.active:
                view.with_context(website_id=self.id).active = False

    def _setup_matradgivaren_menu(self):
        self.ensure_one()
        menus = self.env['website.menu'].search(
            [('website_id', '=', self.id), ('parent_id', '=', self.menu_id.id)])
        menus.filtered(lambda menu: menu.url in REMOVED_MENU_URLS).unlink()
        members = (self.env.ref('base.group_portal') | self.env.ref('base.group_user')).ids
        recipe_readers = self.env.ref('clio_food_recipe.group_clio_food_recipe_portal').ids
        existing = {menu.url for menu in menus.exists()}
        for name, url, sequence in MEMBER_MENU:
            if url not in existing:
                self.env['website.menu'].with_context(lang=LANG_CODE).create({
                    'name': name,
                    'url': url,
                    'website_id': self.id,
                    'parent_id': self.menu_id.id,
                    'sequence': sequence,
                    # Recepten visas bara för dem som får öppna dem.
                    'group_ids': [(6, 0, recipe_readers if url == '/my/recipes' else members)],
                })
