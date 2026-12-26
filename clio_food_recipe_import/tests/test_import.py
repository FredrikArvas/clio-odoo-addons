from unittest.mock import patch

from odoo.addons.clio_food_recipe_import.lib import scrape
from odoo.exceptions import AccessError
from odoo.tests import Form, new_test_user
from odoo.tests.common import TransactionCase, tagged

SITE = 'https://recept.example'
PAGE = f'{SITE}/brod'


@tagged('post_install', '-at_install')
class TestRecipeImport(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.source = cls.env['clio.food.recipe.import.source'].create(
            {'name': 'Testkälla', 'sitemap_url': f'{SITE}/sitemap.xml'})

    def _run(self, *recipes, pages=(PAGE,), text=None, error=None):
        """Kör importen mot en påhittad webbplats och ett påhittat AI-svar."""
        rows = [line for r in recipes for line in r['ingredients']]
        body = text or '<br>'.join(rows) or 'tom'
        sitemap = ''.join(f'<url><loc>{url}</loc></url>' for url in pages)

        def fetch(_self, url):
            if url.endswith('sitemap.xml'):
                return ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                        f'{sitemap}</urlset>').encode()
            return f'<div class="entry-content">{body}</div>'.encode()

        def call(_self, _title, _text):
            if error:
                raise scrape.ScrapeError(error)
            return [dict(r) for r in recipes]

        model = self.registry['clio.food.recipe.import.source']
        with patch.object(model, '_fetch', fetch), patch.object(model, '_call_model', call), \
                patch.object(self.registry['ir.cron'], '_commit_progress', lambda *a, **k: 0):
            self.source._run()

    def _recipe(self, name='Scones', *ingredients):
        return {'name': name, 'yield_text': '8 st', 'instructions': 'Blanda.',
                'ingredients': list(ingredients or ('2 dl grädde', '1 ägg', '1 tsk salt'))}

    def _imported(self):
        return self.env['clio.food.recipe'].with_context(active_test=False).search(
            [('import_page_id.source_id', '=', self.source.id)])

    def test_new_recipe_is_unconfirmed_and_matched(self):
        self._run(self._recipe())
        recipe = self._imported()
        self.assertEqual((recipe.name, recipe.source, recipe.url), ('Scones', 'Testkälla', PAGE))
        self.assertFalse(recipe.is_confirmed)
        self.assertEqual(len(recipe.line_ids), 3)
        self.assertEqual(recipe.instructions, '8 st\nBlanda.')

    def test_unchanged_page_is_not_read_again(self):
        self._run(self._recipe())
        self._run(self._recipe(), error='ska inte anropas')
        self.assertEqual(len(self._imported()), 1)
        self.assertNotIn('ska inte anropas', self.source.last_log)

    def test_changed_recipe_is_updated(self):
        self._run(self._recipe())
        recipe = self._imported()
        recipe.line_ids.filtered(lambda l: not l._is_resolved()).is_harmless = True
        recipe.action_confirm_ingredients()
        self._run(self._recipe('Scones', '3 dl grädde', '1 ägg', '1 tsk salt'))
        self.assertEqual(self._imported(), recipe)
        self.assertIn('3 dl grädde', recipe.ingredient_text)
        self.assertFalse(recipe.is_confirmed)

    def test_edited_recipe_is_not_overwritten(self):
        self._run(self._recipe())
        recipe = self._imported()
        recipe.instructions = 'Min egen version.'
        self._run(self._recipe('Scones', '3 dl grädde', '1 ägg', '1 tsk salt'))
        self.assertEqual(recipe.instructions, 'Min egen version.')
        self.assertIn('2 dl grädde', recipe.ingredient_text)
        self.assertIn('redigerade', self.source.last_log)

    def test_renamed_recipe_keeps_the_record(self):
        self._run(self._recipe())
        recipe = self._imported()
        self._run(self._recipe('Frukostscones'), text='2 dl grädde<br>1 ägg<br>1 tsk salt<br>ny')
        self.assertEqual(self._imported(), recipe)
        self.assertEqual(recipe.name, 'Frukostscones')

    def test_removed_recipe_is_flagged_not_deleted(self):
        self._run(self._recipe(), self._recipe('Bullar', '50 g jäst'))
        self._run(self._recipe())
        missing = self._imported().filtered('is_missing_in_source')
        self.assertEqual(missing.name, 'Bullar')
        self.assertEqual(len(self._imported()), 2)

    def test_invented_line_is_rejected_and_page_read_again(self):
        self._run(self._recipe(), text='2 dl grädde')
        self.assertFalse(self._imported())
        self.assertIn('står inte på sidan', self.source.last_log)
        self.assertFalse(self.source.page_ids.content_hash)

    def test_api_error_is_logged(self):
        self._run(self._recipe(), error='AI-anropet misslyckades (429).')
        self.assertIn('429', self.source.last_log)
        self.assertFalse(self._imported())

    def test_fetch_refuses_other_sites(self):
        with self.assertRaises(scrape.ScrapeError):
            self.source._fetch('https://annan.example/x')

    def test_only_managers_may_fetch(self):
        user = new_test_user(
            self.env, login='import.user', groups='base.group_user,clio_food.group_clio_food_user')
        with self.assertRaises(AccessError):
            self.source.with_user(user).action_fetch()

    def test_form_opens(self):
        Form(self.source)
