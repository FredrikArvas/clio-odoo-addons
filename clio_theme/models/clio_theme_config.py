import json
from pathlib import Path

from odoo import _, api, fields, models
from odoo.exceptions import UserError

COLORS_DIR = Path(__file__).resolve().parent.parent / 'colors'
COLOR_FIELDS = (
    'navbar_bg', 'navbar_border', 'navbar_text',
    'sidebar_bg', 'sidebar_text', 'primary_color',
)
APPLIED_KEY = 'clio_theme.applied_colors'


class ClioThemeConfig(models.Model):
    _name = 'clio.theme.config'
    _description = 'Clio Theme Configuration'
    _rec_name = 'id'

    navbar_bg     = fields.Char('Navbar-bakgrund')
    navbar_border = fields.Char('Navbar-accent/linje')
    navbar_text   = fields.Char('Navbar-text')
    sidebar_bg    = fields.Char('Sidofält bakgrund')
    sidebar_text  = fields.Char('Sidofält text')
    primary_color = fields.Char('Primär accentfärg')

    @api.model_create_multi
    def create(self, vals_list):
        if self.sudo().search_count([]) + len(vals_list) > 1:
            raise UserError(_(
                'Bara ett temainställningsrecord får finnas per databas. '
                'Redigera det befintliga recordet istället.'
            ))
        return super().create(vals_list)

    @api.model
    def _apply_database_colors(self):
        """Läser colors/<databasnamn>.json. Databaser utan fil lämnas orörda."""
        path = COLORS_DIR / ('%s.json' % self.env.cr.dbname)
        if path.is_file():
            self._apply_colors(json.loads(path.read_text(encoding='utf-8')))

    @api.model
    def _apply_colors(self, colors):
        """Skriver filens färger om posten är tom eller orörd sedan förra gången.
        Färger som någon ändrat i administrationen skrivs aldrig över."""
        unknown = set(colors) - set(COLOR_FIELDS)
        if unknown:
            raise ValueError('Okända färgfält: %s' % ', '.join(sorted(unknown)))
        wanted = {name: colors.get(name, '') for name in COLOR_FIELDS}
        params = self.env['ir.config_parameter'].sudo()
        applied = json.loads(params.get_param(APPLIED_KEY) or '{}')
        config = self.sudo().search([], limit=1)
        if config:
            current = {name: config[name] or '' for name in COLOR_FIELDS}
            # Före första körningen räknas en post som orörd om det ifyllda stämmer med
            # filen, så att handinlagda färger kan kompletteras.
            fills_only = not applied and all(
                value in ('', wanted[name]) for name, value in current.items())
            if not fills_only and current not in (applied, wanted):
                return
            config.write(wanted)
        else:
            self.sudo().create(wanted)
        params.set_param(APPLIED_KEY, json.dumps(wanted))

    @api.model
    def get_config(self):
        return self.sudo().search([], limit=1)