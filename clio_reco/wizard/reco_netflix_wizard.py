"""Ladda upp en profils Netflix-historik, och eventuellt kontots betyg."""
import base64

from odoo import api, fields, models

RESULT_LINES = (
    ('new_readings', 'Nya tittningar'),
    ('updated', 'Uppdaterade'),
    ('unchanged', 'Oförändrade'),
    ('new_works', 'Varav nya filmer och serier i katalogen'),
    ('ratings', 'Betyg från filen'),
    ('kept_ratings', 'Egna betyg som behålls'),
)


class RecoNetflixWizard(models.TransientModel):
    """Samma steg som Storytel-guiden, med en betygsfil som tillval."""

    _name = 'clio.reco.netflix.wizard'
    _inherit = 'clio.reco.storytel.wizard'
    _description = 'Importera Netflix'

    ratings_file = fields.Binary(string='Ratings.csv (tillval)', attachment=False)
    ratings_filename = fields.Char()
    profile = fields.Char(string='Profil i betygsfilen')

    @api.onchange('user_id')
    def _onchange_netflix_user(self):
        maps = self.env['clio.reco.person.map'].search([('user_id', '=', self.user_id.id)])
        self.profile = maps.netflix_profile

    @api.onchange('profile', 'ratings_file')
    def _onchange_netflix_input(self):
        self.state = 'draft'
        self.result = False

    def _import_lines(self, content, dry_run):
        ratings = base64.b64decode(self.ratings_file) if self.ratings_file else None
        stats = self.env['clio.reco.netflix']._import_file(
            self.user_id, content, ratings=ratings, profile=self.profile, dry_run=dry_run)
        lines = [f'Filmer och serier i filen: {stats["titles"]}']
        return lines + [f'{label}: {stats[key]}' for key, label in RESULT_LINES if stats[key]]

    def _run(self, dry_run):
        action = super()._run(dry_run)
        if not dry_run:
            self.write({'ratings_file': False, 'ratings_filename': False})
        return action
