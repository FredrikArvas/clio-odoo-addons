from odoo import fields, models, tools


class RecoPerson(models.Model):
    """En rad per person med antal läsningar och betyg (Rekommendationer → Personer)."""

    _name = 'clio.reco.person'
    _description = 'Person (SQL-vy)'
    _auto = False
    _order = 'name'

    name = fields.Char(readonly=True, string='Person')
    user_id = fields.Many2one('res.users', readonly=True, string='Användare')
    read_count = fields.Integer(readonly=True, string='Lästa')
    reading_count = fields.Integer(readonly=True, string='Pågår')
    to_read_count = fields.Integer(readonly=True, string='Vill läsa')
    dnf_count = fields.Integer(readonly=True, string='Avbrutna')
    rating_count = fields.Integer(readonly=True, string='Betyg')

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute("""
            CREATE VIEW clio_reco_person AS
            SELECT
                m.id,
                m.label AS name,
                m.user_id,
                count(r.id) FILTER (WHERE r.status = 'read') AS read_count,
                count(r.id) FILTER (WHERE r.status = 'reading') AS reading_count,
                count(r.id) FILTER (WHERE r.status = 'to-read') AS to_read_count,
                count(r.id) FILTER (WHERE r.status = 'dnf') AS dnf_count,
                (SELECT count(*) FROM clio_reco_rating t WHERE t.user_id = m.user_id) AS rating_count
            FROM clio_reco_person_map m
            LEFT JOIN clio_reco_reading r ON r.user_id = m.user_id
            GROUP BY m.id, m.label, m.user_id
        """)

    def action_view_readings(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('clio_reco.action_clio_reco_reading')
        action['domain'] = [('user_id', '=', self.user_id.id)]
        action['display_name'] = f'Läsningar – {self.name}'
        return action

    def action_view_ratings(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': f'Betyg – {self.name}',
            'res_model': 'clio.reco.rating',
            'views': [(False, 'list'), (False, 'form')],
            'domain': [('user_id', '=', self.user_id.id)],
        }
