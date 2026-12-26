from odoo import fields, models


class RecoTag(models.Model):
    """Personens egna etiketter på en läsning, t.ex. Goodreads-taggar."""

    _name = 'clio.reco.tag'
    _description = 'Läsningstagg'
    _order = 'name'

    name = fields.Char(required=True, string='Tagg')

    reading_count = fields.Integer(compute='_compute_reading_count', string='Antal läsningar')

    _unique_name = models.UniqueIndex('(name)', 'Taggen finns redan.')

    def _compute_reading_count(self):
        # Räknas som den inloggade: kuratorn ser bara sina egna läsningar.
        for rec in self:
            rec.reading_count = self.env['clio.reco.reading'].search_count([('tag_ids', 'in', rec.ids)])

    def action_view_readings(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('clio_reco.action_clio_reco_reading')
        action['domain'] = [('tag_ids', 'in', self.ids)]
        action['display_name'] = f'Läsningar – {self.name}'
        return action
