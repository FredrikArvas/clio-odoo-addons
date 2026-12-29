"""Ladda upp Goodreads bibliotekscsv och importera den till en persons konto."""
from odoo import models

RESULT_LINES = (
    ('new_readings', 'Nya läsningar'),
    ('updated', 'Uppdaterade'),
    ('unchanged', 'Oförändrade'),
    ('new_works', 'Varav nya böcker i katalogen'),
    ('ratings', 'Betyg från filen'),
    ('kept_ratings', 'Egna betyg som behålls'),
    ('queued', 'Till Oklara träffar'),
    ('ignored', 'Tidigare ignorerade'),
)


class RecoGoodreadsWizard(models.TransientModel):
    """Samma steg som Storytel-guiden; bara importen och raderna skiljer."""

    _name = 'clio.reco.goodreads.wizard'
    _inherit = 'clio.reco.storytel.wizard'
    _description = 'Importera Goodreads'

    def _import_lines(self, content, dry_run):
        stats = self.env['clio.reco.goodreads']._import_file(self.user_id, content, dry_run=dry_run)
        return self._stat_lines(stats, RESULT_LINES)
