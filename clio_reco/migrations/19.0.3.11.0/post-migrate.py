"""Verk som redan hittats hos TMDB hämtas om en gång, så att de får beskrivning och upphovsperson."""


def migrate(cr, version):
    # TMDB-id står kvar, så omhämtningen träffar samma post.
    cr.execute("UPDATE clio_media_work SET tmdb_state = NULL WHERE tmdb_state = 'found'")
