"""Lägg de genrer som redan finns i genreträdet."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['clio.media.genre'].search([], order='id')._place_in_tree()
