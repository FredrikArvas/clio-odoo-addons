from odoo import fields, models


class ClioMediaWork(models.Model):
    _inherit = 'clio.media.work'

    reco_series = fields.Char(string='Serie')
    reco_series_number = fields.Char(string='Del i serie')
    reading_ids = fields.One2many('clio.reco.reading', 'work_id', string='Läsningar')
    reading_count = fields.Integer(compute='_compute_reading_count', string='Antal läsningar')

    def _compute_reading_count(self):
        data = self.env['clio.reco.reading']._read_group(
            [('work_id', 'in', self.ids), ('status', '!=', 'not_seen')], ['work_id'], ['__count'])
        counts = {work.id: count for work, count in data}
        for rec in self:
            rec.reading_count = counts.get(rec.id, 0)

    def action_view_readings(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('clio_reco.action_clio_reco_reading')
        action['domain'] = [('work_id', '=', self.id)]
        action['context'] = {'default_work_id': self.id}
        return action
