from odoo import fields, models
from odoo.exceptions import UserError

from .reco_reading import SOURCE_SELECTION


class RecoMatchQueue(models.Model):
    """Oklara titelträffar från import. Inget betyg skrivs förrän raden lösts."""

    _name = 'clio.reco.match.queue'
    _description = 'Oklar träff (importkö)'
    _inherit = ['mail.thread']
    _order = 'state, similarity desc, id'
    _rec_name = 'raw_title'

    user_id = fields.Many2one('res.users', required=True, index=True, ondelete='cascade',
                              string='Person')
    source = fields.Selection(SOURCE_SELECTION, required=True, index=True, string='Källa')
    raw_title = fields.Char(required=True, string='Titel i källan')
    raw_author = fields.Char(string='Författare i källan')
    suggested_work_id = fields.Many2one('clio.media.work', ondelete='set null',
                                        string='Föreslaget verk')
    suggested_author = fields.Char(related='suggested_work_id.author', string='Föreslaget verks författare')
    similarity = fields.Float(digits=(4, 3), string='Likhet')
    reason = fields.Char(string='Skäl')
    rating = fields.Integer(string='Betyg i källan')
    status = fields.Selection(
        [('read', 'Läst/sett'), ('reading', 'Pågår'), ('to-read', 'Vill läsa'), ('dnf', 'Avbruten')],
        string='Status i källan')
    tag_ids = fields.Many2many('clio.reco.tag', string='Taggar')
    date_read = fields.Date(string='Läst')
    date_added = fields.Date(string='Tillagd')
    work_type_id = fields.Many2one('clio.media.work.type', string='Verkstyp')
    state = fields.Selection(
        [('pending', 'Att granska'), ('accepted', 'Kopplad'),
         ('created', 'Nytt verk'), ('ignored', 'Ignorerad')],
        default='pending', required=True, index=True, tracking=True, string='Läge')
    resolved_work_id = fields.Many2one('clio.media.work', ondelete='set null',
                                       string='Kopplat verk')

    _unique_entry = models.UniqueIndex(
        "(user_id, source, raw_title, COALESCE(raw_author, ''))",
        'Samma källrad kan bara ligga en gång i kön.',
    )

    def action_accept(self):
        for rec in self:
            if not rec.suggested_work_id:
                raise UserError('Raden saknar föreslaget verk.')
            rec._resolve(rec.suggested_work_id, 'accepted')

    def action_create_work(self):
        for rec in self:
            work = self.env['clio.reco.import']._create_work({
                'title': rec.raw_title, 'author': rec.raw_author or '', 'genres': [],
            }, rec.work_type_id or self.env.ref('clio_media.work_type_book'))
            rec._resolve(work, 'created')

    def action_ignore(self):
        self.write({'state': 'ignored'})

    def _resolve(self, work, state):
        self.ensure_one()
        self.env['clio.reco.import']._write_entry(self.user_id, work, {
            'rating': self.rating,
            'status': self.status or 'read',
            'date_read': self.date_read and fields.Date.to_string(self.date_read),
            'date_added': self.date_added and fields.Date.to_string(self.date_added),
            'source': self.source,
            'tags': self.tag_ids.mapped('name'),
        })
        self.write({'state': state, 'resolved_work_id': work.id})
