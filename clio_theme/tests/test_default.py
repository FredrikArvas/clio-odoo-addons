import json
import re

from odoo.tests import TransactionCase, tagged

from ..models.clio_theme_config import COLOR_FIELDS, COLORS_DIR


@tagged('post_install', '-at_install')
class TestThemeColors(TransactionCase):

    def setUp(self):
        super().setUp()
        self.Config = self.env['clio.theme.config']
        self.Config.search([]).unlink()
        self.env['ir.config_parameter'].sudo().search(
            [('key', '=', 'clio_theme.applied_colors')]).unlink()

    def test_creates_and_follows_the_file(self):
        self.Config._apply_colors({'navbar_bg': '#222222'})
        self.Config._apply_colors({'navbar_bg': '#333333'})
        self.assertEqual(self.Config.search([]).navbar_bg, '#333333')

    def test_fills_an_empty_record(self):
        self.Config.create({})
        self.Config._apply_colors({'navbar_bg': '#222222'})
        self.assertEqual(self.Config.search([]).navbar_bg, '#222222')

    def test_completes_hand_entered_colours(self):
        self.Config.create({'navbar_bg': '#222222'})
        self.Config._apply_colors({'navbar_bg': '#222222', 'primary_color': '#333333'})
        self.assertEqual(self.Config.search([]).primary_color, '#333333')

    def test_keeps_a_chosen_colour(self):
        self.Config._apply_colors({'navbar_bg': '#222222'})
        self.Config.search([]).navbar_bg = '#444444'
        self.Config._apply_colors({'navbar_bg': '#555555', 'navbar_text': '#FFFFFF'})
        config = self.Config.search([])
        self.assertEqual(config.navbar_bg, '#444444')
        self.assertFalse(config.navbar_text)

    def test_unknown_key_is_rejected(self):
        with self.assertRaises(ValueError):
            self.Config._apply_colors({'navbar_background': '#222222'})

    def test_color_files_are_valid(self):
        for path in COLORS_DIR.glob('*.json'):
            colors = json.loads(path.read_text(encoding='utf-8'))
            self.assertLessEqual(set(colors), set(COLOR_FIELDS), path.name)
            for value in colors.values():
                self.assertRegex(value, re.compile(r'^#[0-9a-fA-F]{6}$'), path.name)
