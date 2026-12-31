"""Det som hämtats från andra Rådgivare. Inga användare, inga konton, inga namn."""
from odoo import api, fields, models

from . import federation_matcher as matcher


class ClioRecoFederationRemotePerson(models.Model):
    _name = 'clio.reco.federation.remote.person'
    _description = 'Federation: person hos annan Rådgivare'
    _order = 'peer_id, person_uid'
    _rec_name = 'person_uid'

    peer_id = fields.Many2one(
        'clio.reco.federation.peer', string='Källa', required=True, ondelete='cascade')
    person_uid = fields.Char(string='Person-id', required=True)
    rating_ids = fields.One2many(
        'clio.reco.federation.remote.rating', 'person_id', string='Betyg')
    has_identical_profile = fields.Boolean(
        string='Identisk betygsprofil',
        help='Exakt samma betyg som en annan person, men ett annat id. Kan vara samma människa.')

    _unique_person = models.Constraint('UNIQUE(peer_id, person_uid)', 'Personen finns redan.')

    @api.model
    def _flag_identical_profiles(self, minimum):
        """Jämför på (lokalt verk, betyg). Den första med en viss profil flaggas inte."""
        contexts = self.env['clio.reco.federation.selection']._shared_contexts()
        local = {}
        for rating in self.env['clio.reco.rating'].sudo().search(
                [('context_id', 'in', contexts)]):
            local.setdefault(rating.user_id.id, set()).add((rating.work_id.id, rating.score))
        seen = {frozenset(profile) for profile in local.values() if len(profile) >= minimum}
        identical = self.browse()
        for person in self.sudo().search([], order='id'):
            profile = frozenset(
                (rating.work_id.id, rating.score)
                for rating in person.rating_ids if rating.work_id)
            if len(profile) < minimum:
                continue
            if profile in seen:
                identical |= person
            seen.add(profile)
        everyone = self.sudo().search([])
        identical.has_identical_profile = True
        (everyone - identical).has_identical_profile = False


class ClioRecoFederationRemoteRating(models.Model):
    _name = 'clio.reco.federation.remote.rating'
    _description = 'Federation: betyg från annan Rådgivare'
    _order = 'peer_id, id'
    _rec_name = 'item_uid'

    peer_id = fields.Many2one(
        'clio.reco.federation.peer', string='Källa', required=True, ondelete='cascade')
    person_id = fields.Many2one(
        'clio.reco.federation.remote.person', string='Person', required=True, ondelete='cascade',
        index=True)
    item_uid = fields.Char(string='Radens id', required=True)
    work_keys = fields.Json(string='Verkets nycklar')
    work_id = fields.Many2one(
        'clio.media.work', string='Lokalt verk', ondelete='set null', index=True)
    match_state = fields.Selection(
        [(matcher.FOUND, 'Hittat'), (matcher.MISSING, 'Saknas'),
         (matcher.AMBIGUOUS, 'Tvetydigt')], string='Matchning', required=True)
    score = fields.Integer(string='Betyg', aggregator='avg')
    scale_min = fields.Integer(string='Skala från', aggregator=None)
    scale_max = fields.Integer(string='Skala till', aggregator=None)

    _unique_item = models.Constraint('UNIQUE(peer_id, item_uid)', 'Raden finns redan.')

    def _match(self):
        """(Om)matchar mot lokala verk."""
        matches = self.env['clio.reco.federation.matcher']._match_works(
            [rating.work_keys for rating in self])
        for rating, (work, state) in zip(self, matches):
            if rating.work_id != work or rating.match_state != state:
                rating.write({'work_id': work.id, 'match_state': state})
