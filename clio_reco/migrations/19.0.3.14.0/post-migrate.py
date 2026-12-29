"""Slå ihop genrer som bara skiljer sig i versaler. Den äldsta behålls."""
from odoo import SUPERUSER_ID, api

USER_FIELDS = ('reco_genre_never_ids', 'reco_genre_avoid_ids')


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {'active_test': False})
    kept = {}
    for genre in env['clio.media.genre'].search([], order='id'):
        keep = kept.setdefault((genre.name or '').strip().lower(), genre)
        if keep == genre:
            continue
        move = [(3, genre.id), (4, keep.id)]
        env['clio.media.work'].search([('genre_ids', 'in', genre.ids)]).write({'genre_ids': move})
        for name in USER_FIELDS:
            env['res.users'].search([(name, 'in', genre.ids)]).write({name: move})
        genre.unlink()
