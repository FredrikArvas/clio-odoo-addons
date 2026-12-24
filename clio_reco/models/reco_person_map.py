from odoo import fields, models


class RecoPersonMap(models.Model):
    _name = 'clio.reco.person.map'
    _description = 'Personmappning mot externa källor'
    _inherit = ['mail.thread']
    _order = 'label'
    _rec_name = 'label'

    user_id = fields.Many2one('res.users', required=True, ondelete='cascade', index=True,
                              string='Användare', tracking=True)
    label = fields.Char(required=True, index=True, string='Etikett i källfiler',
                        help='Namnet som personen har i importfilerna (t.ex. kolumnen Person).',
                        tracking=True)
    goodreads_source = fields.Char(string='Goodreads-källa',
                                   help='Filnamn eller profil-id för Goodreads-listan.')
    netflix_profile = fields.Char(string='Netflix-profil', tracking=True)
    storytel_account = fields.Char(string='Storytel-konto')
    filemaker_pers_id = fields.Char(string='FileMaker Pers-ID', tracking=True)
    is_filemaker_verified = fields.Boolean(
        string='FM-mappning verifierad', tracking=True,
        help='FileMaker-betyg importeras bara när mappningen är verifierad.')
    note = fields.Text(string='Anteckning')

    _unique_user = models.Constraint('UNIQUE(user_id)', 'En mappning per användare.')
    _unique_label = models.Constraint('UNIQUE(label)', 'Etiketten måste vara unik.')
