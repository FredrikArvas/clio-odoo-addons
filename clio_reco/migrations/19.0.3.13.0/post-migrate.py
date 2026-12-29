"""Verk som redan hittats hos TMDB hämtas om en gång: genrer och antal röster."""


def migrate(cr, version):
    cr.execute("UPDATE clio_media_work SET tmdb_state = NULL WHERE tmdb_state = 'found'")
