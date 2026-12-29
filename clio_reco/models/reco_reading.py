from odoo import api, fields, models

READ_STATUSES = ('read', 'reading', 'dnf')
NOT_SEEN = 'not_seen'

SOURCE_SELECTION = [
    ('goodreads', 'Goodreads'),
    ('notion', 'Notion'),
    ('storytel', 'Storytel'),
    ('netflix', 'Netflix'),
    ('filemaker', 'FileMaker'),
    ('manual', 'Manuellt'),
]


class RecoReading(models.Model):
    _name = 'clio.reco.reading'
    _description = 'Läsning/tittning'
    _inherit = ['mail.thread']
    _order = 'date_read desc, date_added desc, id desc'

    user_id = fields.Many2one('res.users', required=True, index=True, ondelete='cascade',
                              default=lambda self: self.env.user, string='Person')
    work_id = fields.Many2one('clio.media.work', required=True, index=True, ondelete='cascade',
                              string='Verk')
    work_type_id = fields.Many2one(related='work_id.work_type_id', store=True, string='Verkstyp')
    status = fields.Selection(
        [('read', 'Läst/sett'), ('reading', 'Pågår'), ('to-read', 'Vill läsa'), ('dnf', 'Avbruten'), (NOT_SEEN, 'Inte läst/sett')],
        required=True, default='read', index=True, tracking=True,
    )
    date_read = fields.Date(string='Läst/sett', copy=False)
    date_added = fields.Date(string='Tillagd', copy=False)
    format = fields.Selection(
        [('physical', 'Fysisk'), ('ebook', 'E-bok'), ('audio', 'Ljudbok'),
         ('video', 'Video'), ('unknown', 'Okänt')],
        default='unknown', required=True, string='Format',
    )
    source = fields.Selection(SOURCE_SELECTION, default='manual', required=True, index=True,
                              string='Källa')
    progress = fields.Float(string='Andel (%)', digits=(5, 1),
                            help='Hur stor del som lästs/setts (Storytel, Netflix).')
    episode_count = fields.Integer(string='Antal avsnitt',
                                   help='Antal sedda avsnitt när verket är en serie.')
    is_hidden_signal = fields.Boolean(
        string='Dölj som smaksignal',
        help='Läsningen räknas inte som implicit gillande (t.ex. barn på fel profil).')
    tag_ids = fields.Many2many('clio.reco.tag', string='Taggar')
    is_read = fields.Boolean(compute='_compute_is_read', store=True, string='Räknas som läst')

    # Omläsning stöds: unik per (person, verk, läsdatum), tomt datum räknas som ett värde.
    _unique_user_work_date = models.UniqueIndex(
        "(user_id, work_id, COALESCE(date_read, '1900-01-01'::date))",
        'En person kan bara ha en läsning av samma verk per datum.',
    )

    # Har personen svarat "inte sett" får en import inte göra verket sett igen.
    # Ändrar en människa till "läst/sett" är det svaret som gäller.

    @api.model_create_multi
    def create(self, vals_list):
        vals_list = [dict(vals) for vals in vals_list]
        for vals in vals_list:
            if vals.get('status', 'read') != 'read':
                continue
            skip = self._skip_of(vals.get('user_id') or self.env.uid, vals.get('work_id'))
            if skip and self.env.su:  # importen går via sudo()
                vals['status'] = NOT_SEEN
            else:
                skip.unlink()
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('status') != 'read':
            return super().write(vals)
        skipped = self.browse()
        for rec in self:
            skip = rec._skip_of(vals.get('user_id') or rec.user_id.id,
                                vals.get('work_id') or rec.work_id.id)
            if skip and self.env.su:
                skipped |= rec
            else:
                skip.unlink()
        if skipped:
            super(RecoReading, skipped).write(dict(vals, status=NOT_SEEN))
        return super(RecoReading, self - skipped).write(vals)

    @api.model
    def _skip_of(self, user_id, work_id):
        return self.env['clio.reco.skip'].sudo().search(
            [('user_id', '=', user_id), ('work_id', '=', work_id)])

    @api.depends('status')
    def _compute_is_read(self):
        for rec in self:
            rec.is_read = rec.status in READ_STATUSES

    @api.depends('user_id', 'work_id', 'status')
    def _compute_display_name(self):
        labels = dict(self._fields['status'].selection)
        for rec in self:
            rec.display_name = f'{rec.user_id.name or "?"} – {rec.work_id.name or "?"} ({labels.get(rec.status, "")})'
