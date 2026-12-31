import uuid

from odoo import api, models

DATABASE_UID_PARAMETER = 'clio_reco_federation.database_uid'
# Byts efter återställning: då gäller inte mottagarnas löpnummer längre.
EPOCH_PARAMETER = 'clio_reco_federation.epoch'


class ClioRecoFederationIdentity(models.AbstractModel):
    _name = 'clio.reco.federation.identity'
    _description = 'Federation: databasens id'

    @api.model
    def _database_uid(self):
        return self.env['ir.config_parameter'].sudo().get_param(DATABASE_UID_PARAMETER)

    @api.model
    def _ensure_database_uid(self):
        """Körs vid installation och uppgradering. Ett befintligt id behålls."""
        current = self._database_uid()
        if current:
            return current
        current = str(uuid.uuid4())
        self.env['ir.config_parameter'].sudo().set_param(DATABASE_UID_PARAMETER, current)
        return current

    @api.model
    def _epoch(self):
        return self.env['ir.config_parameter'].sudo().get_param(EPOCH_PARAMETER)

    @api.model
    def _new_epoch(self):
        current = str(uuid.uuid4())
        self.env['ir.config_parameter'].sudo().set_param(EPOCH_PARAMETER, current)
        return current

    @api.model
    def _ensure_epoch(self):
        return self._epoch() or self._new_epoch()
