from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import html2plaintext


class ClioMediaWorkReco(models.Model):
    _inherit = 'clio.media.work'

    shop_url = fields.Char(
        string='Köplänk (reklam)', copy=False,
        help='Annonslänk till en bokhandel. Visas i portalen märkt "Reklamlänk".')
    shop_name = fields.Char(string='Bokhandel', copy=False)
    rating_ids = fields.One2many('clio.reco.rating', 'work_id', string='Betyg')
    rating_count = fields.Integer(compute='_compute_rating_count', string='Antal betyg')

    @api.constrains('shop_url')
    def _check_shop_url(self):
        for work in self:
            if work.shop_url and not work.shop_url.startswith('https://'):
                raise ValidationError('Köplänken måste börja med https://.')

    def _book_extra(self):
        """Text och köplänk till portalens bokkort. Tomt för annat än böcker.

        Texten lämnas ut utan HTML, så att en inläst beskrivning inte kan få
        läsarens webbläsare att hämta något utifrån.
        """
        self.ensure_one()
        is_book = self.work_type_id.code == 'book'
        text = html2plaintext(self.description or '').strip() if is_book else ''
        return {
            'blurb': text,
            'shop_url': is_book and self.shop_url or False,
            'shop_name': self.shop_name or 'bokhandeln',
        }

    def _compute_rating_count(self):
        rating_data = self.env['clio.reco.rating'].read_group(
            [('work_id', 'in', self.ids)],
            ['work_id'],
            ['work_id'],
        )
        counts = {d['work_id'][0]: d['work_id_count'] for d in rating_data}
        for rec in self:
            rec.rating_count = counts.get(rec.id, 0)

    def action_view_ratings(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Betyg',
            'res_model': 'clio.reco.rating',
            'view_mode': 'list,form',
            'domain': [('work_id', '=', self.id)],
            'context': {'default_work_id': self.id},
        }
