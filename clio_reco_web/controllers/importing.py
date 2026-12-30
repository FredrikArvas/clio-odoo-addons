"""Läsa in sin egen historik från Goodreads, Netflix och Storytel.

Varje tjänst har en egen uppladdningssida; vägledningen är webbplatssidor
(views/guide_pages.xml). Importen görs
alltid till den inloggades konto; inget användar-id tas emot. Filen sparas
inte. Tolkning och skrivning ligger i clio_reco:s importtjänster.
"""
import csv

from odoo import http
from odoo.addons.clio_reco.wizard.reco_goodreads_wizard import RESULT_LINES as GOODREADS_LINES
from odoo.addons.clio_reco.wizard.reco_netflix_wizard import RESULT_LINES as NETFLIX_LINES
from odoo.addons.clio_reco.wizard.reco_storytel_wizard import RESULT_LINES as STORYTEL_LINES
from odoo.exceptions import UserError
from odoo.http import request

MEGABYTE = 1024 * 1024
# Portalens tak är snävare än backoffice för Netflix: en profils historik är liten.
SOURCES = {
    'goodreads': {'name': 'Goodreads', 'model': 'clio.reco.goodreads', 'lines': GOODREADS_LINES,
                  'total': ('books', 'Böcker i filen'), 'max_bytes': 5 * MEGABYTE},
    'netflix': {'name': 'Netflix', 'model': 'clio.reco.netflix', 'lines': NETFLIX_LINES,
                'total': ('titles', 'Filmer och serier i filen'), 'max_bytes': 2 * MEGABYTE},
    'storytel': {'name': 'Storytel', 'model': 'clio.reco.storytel', 'lines': STORYTEL_LINES,
                 'total': ('books', 'Böcker i filen'), 'max_bytes': 2 * MEGABYTE},
}


class RecoImportPortal(http.Controller):

    @http.route('/my/reco/import', type='http', auth='user', website=True, methods=['GET'])
    def import_index(self, **kw):
        return request.render('clio_reco_web.portal_import_index',
                              {'page_name': 'reco', 'sources': SOURCES})

    @http.route('/my/reco/import/<string:source>', type='http', auth='user', website=True,
                methods=['GET'])
    def import_page(self, source, **kw):
        if source not in SOURCES:
            return request.not_found()
        return self._render(source)

    @http.route('/my/reco/import/<string:source>', type='http', auth='user', website=True,
                methods=['POST'])
    def import_file(self, source, action='preview', **post):
        if source not in SOURCES:
            return request.not_found()
        config = SOURCES[source]
        # Allt annat än ett uttryckligt "import" är en förhandsvisning.
        dry_run = action != 'import'
        upload = request.httprequest.files.get('file')
        content = upload.read(config['max_bytes'] + 1) if upload else b''
        if not content:
            return self._render(source, error='Välj en fil först.')
        if len(content) > config['max_bytes']:
            return self._render(source, error='Filen är för stor. Är det rätt fil?')
        try:
            stats = request.env[config['model']]._import_file(
                request.env.user, content, dry_run=dry_run)
        except UserError as error:
            return self._render(source, error=str(error))
        except csv.Error:
            return self._render(source, error='Filen går inte att läsa som CSV.')
        return self._render(source, result=self._result(config, stats, dry_run))

    # ------------------------------------------------------------ hjälpare

    def _result(self, config, stats, dry_run):
        total_key, total_label = config['total']
        lines = [(total_label, stats[total_key])]
        lines += [(label, stats[key]) for key, label in config['lines'] if stats[key]]
        return {
            'is_preview': dry_run,
            'lines': lines,
            'queued': stats.get('queued', 0),
            'pending_isbn': stats.get('pending_isbn', 0),
        }

    def _render(self, source, result=None, error=None):
        return request.render(f'clio_reco_web.portal_import_{source}', {
            'page_name': 'reco',
            'source': source,
            'source_name': SOURCES[source]['name'],
            'result': result,
            'error': error,
        })
