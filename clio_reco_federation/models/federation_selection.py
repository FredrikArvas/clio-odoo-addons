"""Vilka betyg som får lämna databasen, och i vilken form."""
from odoo import api, models

# Bara de allmänna kvalitetsbetygen går att översätta mellan databaser.
SHARED_CONTEXTS = ('clio_reco.context_bokbetyg', 'clio_reco.context_filmbetyg')
SHARED_ORIGINS = ('manual', 'import')
MIN_SHARED_RATINGS = 5


class ClioRecoFederationSelection(models.AbstractModel):
    _name = 'clio.reco.federation.selection'
    _description = 'Federation: urval av betyg'

    @api.model
    def _shared_contexts(self):
        return [context.id for context in
                (self.env.ref(name, raise_if_not_found=False) for name in SHARED_CONTEXTS)
                if context and not context.is_sensitive]

    @api.model
    def _minimum_ratings(self):
        return MIN_SHARED_RATINGS

    @api.model
    def _shareable_ratings(self, user):
        Rating = self.env['clio.reco.rating'].sudo()
        if not user._reco_federation_recipients():
            return Rating
        contexts = self._shared_contexts()
        ratings = Rating.search([
            ('user_id', '=', user.id),
            ('context_id', 'in', contexts),
            ('origin', 'in', SHARED_ORIGINS),
            ('consent', '!=', 'withdrawn'),
        ])
        return ratings if len(ratings) >= MIN_SHARED_RATINGS else Rating

    @api.model
    def _payload(self, rating):
        """Allt som skickas om ett betyg. Inget annat får läggas till utan nytt samtycke."""
        rating = rating.sudo()
        return {
            'person': rating.user_id.reco_federation_uid,
            'work': self.env['clio.reco.federation.matcher']._work_keys(rating.work_id),
            'score': rating.score,
            'scale': [rating.context_id.scale_min, rating.context_id.scale_max],
        }
