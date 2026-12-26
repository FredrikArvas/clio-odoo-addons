from odoo import fields, models, tools


class RecoMembership(models.Model):
    """En rad per person och smakgrupp (Rekommendationer → Medlemmar)."""

    _name = 'clio.reco.membership'
    _description = 'Medlemskap i smakgrupp (SQL-vy)'
    _auto = False
    _order = 'group_id, user_id'
    _rec_name = 'user_id'

    group_id = fields.Many2one('clio.reco.group', readonly=True, string='Smakgrupp')
    user_id = fields.Many2one('res.users', readonly=True, string='Person')
    kind = fields.Selection(
        [('family', 'Familj'), ('bookclub', 'Bokklubb'), ('other', 'Annat')],
        readonly=True, string='Typ')

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute("""
            CREATE VIEW clio_reco_membership AS
            SELECT
                row_number() OVER (ORDER BY rel.group_id, rel.user_id) AS id,
                rel.group_id,
                rel.user_id,
                g.kind
            FROM clio_reco_group_member_rel rel
            JOIN clio_reco_group g ON g.id = rel.group_id
            WHERE g.active
        """)
