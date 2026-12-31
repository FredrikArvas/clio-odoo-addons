import logging

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import html2plaintext

from ..lib import openlibrary

_logger = logging.getLogger(__name__)

# Systemparametrar för köplänkar ur ISBN. Utan mall skapas inga länkar.
LINK_TEMPLATE_PARAMETER = 'clio_reco.shop_link_template'
LINK_NAME_PARAMETER = 'clio_reco.shop_link_name'
ISBN_PLACEHOLDER = '{isbn}'
SWEDISH_ISBN_PREFIX = '97891'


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
        url, name = self.shop_url, self.shop_name
        if is_book and not url:
            url, name = self._isbn_shop_link()
        return {
            'blurb': text,
            'shop_url': is_book and url or False,
            'shop_name': name or 'bokhandeln',
        }

    def _isbn_shop_link(self):
        """(länk, butik) ur mallen och verkets ISBN, eller (False, False)."""
        config = self.env['ir.config_parameter'].sudo()
        template = (config.get_param(LINK_TEMPLATE_PARAMETER) or '').strip()
        if not template:
            return False, False
        if not template.startswith('https://') or ISBN_PLACEHOLDER not in template:
            _logger.warning('%s ska börja med https:// och innehålla %s; inga köplänkar skapas.',
                            LINK_TEMPLATE_PARAMETER, ISBN_PLACEHOLDER)
            return False, False
        isbn = self._shop_isbn()
        if not isbn:
            return False, False
        return (template.replace(ISBN_PLACEHOLDER, isbn),
                config.get_param(LINK_NAME_PARAMETER))

    def _shop_isbn(self):
        """ISBN-13 att länka på, svensk utgåva före andra."""
        values = self.sudo().identifier_ids.filtered(lambda i: i.scheme == 'isbn').mapped('value')
        numbers = [n for n in map(openlibrary.clean_isbn, values) if n and len(n) == 13]
        numbers.sort(key=lambda n: (not n.startswith(SWEDISH_ISBN_PREFIX), n))
        return numbers[0] if numbers else None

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
