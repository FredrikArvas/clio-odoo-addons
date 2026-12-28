from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Röstetalen blev beräknade fält. Räkna fram dem för rader som redan finns."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    rader = env["gsf.stamma.rad"].search([])
    for namn in ("rostetal_huvud", "rostetal_andel"):
        env.add_to_compute(rader._fields[namn], rader)
    rader.flush_recordset()
