"""Tidigare "inte sett"-svar lämnade läsningen som läst/sett. Ge dem rätt status."""


def migrate(cr, version):
    cr.execute("""
        UPDATE clio_reco_reading r SET status = 'not_seen', is_read = FALSE
          FROM clio_reco_skip s
         WHERE s.user_id = r.user_id AND s.work_id = r.work_id AND r.status = 'read'
    """)
