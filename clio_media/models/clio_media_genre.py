from odoo import api, fields, models

from .genre_tree import GROUP_CODES, GROUP_OF


class ClioMediaGenre(models.Model):
    _name = "clio.media.genre"
    _description = "Clio Media — Genre"
    _parent_store = True
    _order = "name"

    name = fields.Char(string="Genre", required=True, translate=True)
    color = fields.Integer(string="Färg", default=0)
    parent_id = fields.Many2one(
        "clio.media.genre", string="Grupp", index=True, ondelete="set null")
    parent_path = fields.Char(index=True)
    child_ids = fields.One2many("clio.media.genre", "parent_id", string="Genrer i gruppen")
    standard_code = fields.Char(
        string="Standardkod",
        help="Gruppens motsvarighet i ETSI EN 300 468 (DVB) och Thema.")

    @api.model_create_multi
    def create(self, vals_list):
        genres = super().create(vals_list)
        genres._place_in_tree()
        return genres

    def _place_in_tree(self):
        """Lägg kända genrer i sin grupp. En grupp som satts för hand lämnas kvar."""
        for genre in self:
            key = (genre.name or "").strip().casefold()
            if key in GROUP_CODES and not genre.standard_code:
                genre.standard_code = GROUP_CODES[key]
            if key in GROUP_OF and not genre.parent_id and not genre.child_ids:
                genre.parent_id = self._group(*GROUP_OF[key])

    @api.model
    def _group(self, name, code):
        group = self.search([("name", "=ilike", name)], order="id", limit=1)
        return group or self.create({"name": name, "standard_code": code})
