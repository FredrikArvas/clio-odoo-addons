"""Fyll i "Ifyllt av" på befintliga betyg.

Importerade och AI-satta får systemkontot, som kör importen. Manuella får
personen själv, så att ett ombud inte kan ändra dem.
"""
import logging

from odoo import SUPERUSER_ID

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    cr.execute("""
        UPDATE clio_reco_rating
           SET entered_by_id = CASE WHEN origin = 'manual' THEN user_id ELSE %s END
         WHERE entered_by_id IS NULL
    """, (SUPERUSER_ID,))
    _logger.info('clio_reco: "Ifyllt av" satt på %s betyg', cr.rowcount)
