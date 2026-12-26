import logging
import os

import requests

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from ..lib import scrape

_logger = logging.getLogger(__name__)

MANAGER_GROUP = 'clio_food.group_clio_food_manager'
USER_AGENT = 'clio-recipe-import/1.0'
FETCH_TIMEOUT = 30
AI_TIMEOUT = 180
MAX_BYTES = 2_000_000
MAX_PAGES = 200
# Så stor andel gemensamma ingrediensrader krävs för att räknas som ett omdöpt recept.
SAME_RECIPE = 0.6


class ClioFoodRecipeImportSource(models.Model):
    _name = 'clio.food.recipe.import.source'
    _description = 'Receptwebbplats'
    _inherit = ['mail.thread']
    _order = 'name'

    name = fields.Char(string='Källa', required=True, help='Skrivs som källa på recepten.')
    sitemap_url = fields.Char(string='Sitemap', required=True)
    active = fields.Boolean(default=True)
    is_requested = fields.Boolean(string='Hämtning beställd', readonly=True, copy=False)
    last_run = fields.Datetime(string='Senast körd', readonly=True, copy=False)
    last_log = fields.Text(string='Senaste körningen', readonly=True, copy=False)
    page_ids = fields.One2many(
        'clio.food.recipe.import.page', 'source_id', string='Sidor', readonly=True)
    recipe_count = fields.Integer(string='Recept', compute='_compute_recipe_count')

    @api.depends('page_ids.recipe_ids')
    def _compute_recipe_count(self):
        for source in self:
            source.recipe_count = len(source.page_ids.recipe_ids)

    def action_fetch(self):
        """Beställ en hämtning. Den körs i bakgrunden, en sida i taget."""
        if not self.env.user.has_group(MANAGER_GROUP):
            raise AccessError('Du har inte behörighet att hämta recept.')
        self.check_access('write')
        self.is_requested = True
        self.env.ref('clio_food_recipe_import.cron_fetch').sudo()._trigger()
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'message': 'Hämtningen startar inom någon minut.', 'type': 'info'},
        }

    def action_open_recipes(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'clio_food_recipe.action_clio_food_recipe')
        action['domain'] = [('import_page_id.source_id', '=', self.id)]
        return action

    @api.model
    def _cron_fetch(self, requested_only=True):
        domain = [('is_requested', '=', True)] if requested_only else []
        sources = self.search(domain)
        for source in sources:
            source._run()
            self.env['ir.cron']._commit_progress(1, remaining=0)

    def _run(self):
        """Hämta alla sidor. Ett fel på en sida stoppar inte de andra."""
        self.ensure_one()
        log, counts = [], dict.fromkeys(('new', 'updated', 'kept', 'missing', 'unchanged'), 0)
        try:
            urls = scrape.parse_sitemap(self._fetch(self.sitemap_url), self.sitemap_url)
            for url in urls[:MAX_PAGES]:
                self._run_page(url, counts, log)
                self.env['ir.cron']._commit_progress(0)
            gone = self.page_ids.filtered(lambda p: p.url not in urls).recipe_ids
            self._flag_missing(gone, counts, log)
        except scrape.ScrapeError as exc:
            _logger.warning('clio_food_recipe_import: %s: %s', self.name, exc)
            log.append(str(exc))
        summary = (
            f'{counts["new"]} nya, {counts["updated"]} uppdaterade, {counts["kept"]} '
            f'redigerade och orörda, {counts["missing"]} borttagna på webbplatsen, '
            f'{counts["unchanged"]} oförändrade sidor.')
        self.write({
            'is_requested': False, 'last_run': fields.Datetime.now(),
            'last_log': '\n'.join([summary] + log)})
        if log or counts['new'] or counts['updated'] or counts['missing']:
            self.message_post(body=summary)

    def _fetch(self, url):
        if not scrape.same_site(url, self.sitemap_url):
            raise scrape.ScrapeError(f'Adressen hämtas inte, den måste vara https: {url}')
        try:
            with requests.get(url, headers={'User-Agent': USER_AGENT}, timeout=FETCH_TIMEOUT,
                              allow_redirects=False, stream=True) as response:
                if response.status_code != 200:
                    raise scrape.ScrapeError(f'{url} svarade {response.status_code}.')
                body = response.raw.read(MAX_BYTES + 1, decode_content=True)
        except requests.RequestException as exc:
            raise scrape.ScrapeError(f'{url} gick inte att hämta ({type(exc).__name__}).') from exc
        if len(body) > MAX_BYTES:
            raise scrape.ScrapeError(f'{url} är för stor.')
        return body

    def _run_page(self, url, counts, log):
        page = self.page_ids.filtered(lambda p: p.url == url)
        try:
            title, text = scrape.page_text(self._fetch(url).decode('utf-8', errors='replace'))
            content_hash = scrape.digest(title, text)
            if page and page.content_hash == content_hash:
                counts['unchanged'] += 1
                return
            # En sida utan siffror har inga mängder, till exempel en kategorisida.
            parsed = self._call_model(title, text) if any(c.isdigit() for c in text) else []
        except scrape.ScrapeError as exc:
            _logger.warning('clio_food_recipe_import: %s: %s', url, exc)
            log.append(f'{url}: {exc}')
            return
        approved, notes = scrape.check_recipes(parsed, text)
        log.extend(f'{url}: {note}' for note in notes)
        page = page or self.env['clio.food.recipe.import.page'].create(
            {'source_id': self.id, 'url': url})
        is_complete = len(approved) == len(parsed)
        self._store(page, approved, is_complete, counts, log)
        # En sida med utelämnade recept läses om nästa gång.
        page.content_hash = content_hash if is_complete else False

    def _call_model(self, title, text):
        config = self.env['ir.config_parameter'].sudo()
        model = config.get_param('clio_food_recipe_import.llm_model') or scrape.MODEL_HAIKU
        api_key = os.environ.get(
            config.get_param('clio_food_recipe_import.llm_api_key_env') or 'ANTHROPIC_API_KEY')
        if not api_key:
            raise scrape.ScrapeError('Ingen API-nyckel är inställd på servern.')
        try:
            response = requests.post(
                scrape.ANTHROPIC_URL,
                headers={'x-api-key': api_key, 'content-type': 'application/json',
                         'anthropic-version': scrape.ANTHROPIC_VERSION},
                json=scrape.build_request(title, text, model), timeout=AI_TIMEOUT)
            response.raise_for_status()
            data = response.json()
        except (requests.RequestException, ValueError) as exc:
            failed = getattr(exc, 'response', None)
            status = getattr(failed, 'status_code', None)
            _logger.warning(
                'clio_food_recipe_import: API-fel %s status=%s %s', type(exc).__name__, status,
                failed.text[:500] if failed is not None else '')
            raise scrape.ScrapeError(f'AI-anropet misslyckades ({status or type(exc).__name__}).') \
                from exc
        usage = data.get('usage') or {}
        _logger.info(
            'clio_food_recipe_import: %s tokens in=%s ut=%s', data.get('model'),
            usage.get('input_tokens'), usage.get('output_tokens'))
        return scrape.parse_response(data)

    def _store(self, page, recipes, is_complete, counts, log):
        """Skapa eller uppdatera sidans recept. Recept raderas aldrig."""
        Recipe = self.env['clio.food.recipe'].with_context(active_test=False)
        unmatched = Recipe.search([('import_page_id', '=', page.id)])
        pairs, rest = [], []
        for data in recipes:
            found = unmatched.filtered(
                lambda r: r.name.casefold() == data['name'].casefold())[:1]
            unmatched -= found
            pairs.append((found, data)) if found else rest.append(data)
        for data in rest:
            found = max(
                unmatched, default=Recipe,
                key=lambda r: scrape.overlap(
                    (r.ingredient_text or '').split('\n'), data['ingredients']))
            if found and scrape.overlap(
                    (found.ingredient_text or '').split('\n'), data['ingredients']) < SAME_RECIPE:
                found = Recipe
            unmatched -= found
            pairs.append((found, data))
        for recipe, data in pairs:
            if recipe:
                self._update_recipe(recipe, data, counts)
            else:
                self._create_recipe(page, data)
                counts['new'] += 1
        # Utelämnade recept får inte se borttagna ut.
        if is_complete:
            self._flag_missing(unmatched, counts, log)

    def _values(self, data):
        instructions = data['instructions']
        if data['yield_text'] and data['yield_text'] not in instructions:
            instructions = f'{data["yield_text"]}\n{instructions}'.strip()
        return {
            'name': data['name'],
            'ingredient_text': '\n'.join(data['ingredients']),
            'instructions': instructions,
        }

    def _create_recipe(self, page, data):
        values = self._values(data)
        recipe = self.env['clio.food.recipe'].with_context(
            mail_create_nolog=True, tracking_disable=True,
        ).create(dict(values, source=self.name, url=page.url, import_page_id=page.id))
        recipe.action_read_ingredients()
        recipe.write({'import_hash': recipe._content_hash(),
                      'source_hash': scrape.digest(*values.values())})

    def _update_recipe(self, recipe, data, counts):
        values = self._values(data)
        source_hash = scrape.digest(*values.values())
        recipe.is_missing_in_source = False
        if recipe.source_hash == source_hash:
            return
        recipe.source_hash = source_hash
        if recipe._content_hash() != recipe.import_hash:
            counts['kept'] += 1
            recipe.message_post(
                body='Receptet har ändrats på webbplatsen. Det har redigerats här och '
                     'skrivs därför inte över.\n' + '\n'.join(data['ingredients']))
            return
        changed = {key: value for key, value in values.items() if (recipe[key] or '') != value}
        if not changed:
            return
        recipe.write(changed)
        if 'ingredient_text' in changed:
            recipe.action_read_ingredients()
        recipe.import_hash = recipe._content_hash()
        counts['updated'] += 1
        recipe.message_post(body='Uppdaterat från webbplatsen.')

    def _flag_missing(self, recipes, counts, log):
        for recipe in recipes.filtered(lambda r: not r.is_missing_in_source):
            recipe.is_missing_in_source = True
            recipe.message_post(body='Receptet hittas inte längre på webbplatsen.')
            log.append(f'Saknas på webbplatsen: {recipe.name}')
            counts['missing'] += 1


class ClioFoodRecipeImportPage(models.Model):
    _name = 'clio.food.recipe.import.page'
    _description = 'Importerad receptsida'
    _order = 'url'
    _rec_name = 'url'

    source_id = fields.Many2one(
        'clio.food.recipe.import.source', string='Källa', required=True, index=True,
        ondelete='cascade')
    url = fields.Char(string='Adress', required=True)
    content_hash = fields.Char()
    recipe_ids = fields.One2many('clio.food.recipe', 'import_page_id', string='Recept')

    _source_url_uniq = models.Constraint('UNIQUE(source_id, url)', 'Sidan finns redan.')
