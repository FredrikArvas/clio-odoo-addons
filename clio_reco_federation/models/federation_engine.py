"""Fjärrtvillingarna: hämtade betyg som underlag i rekommendationsmotorn.

Fjärrpersoner är bara nycklar. De får inga konton, visas aldrig med namn och
deras betyg lämnar aldrig motorn ett och ett.
"""
import logging

from odoo import api, models

from odoo.addons.clio_reco.lib import engine_core

_logger = logging.getLogger(__name__)

KEY_PREFIX = 'remote:'
# Sätts vid mätning, för att köra samma fråga utan fjärrbetyg.
WITHOUT_FEDERATION = 'reco_without_federation'


class RecoEngine(models.AbstractModel):
    _inherit = 'clio.reco.engine'

    @api.model
    def _external_signals(self, persons, contexts, types):
        external = super()._external_signals(persons, contexts, types)
        if self.env.context.get(WITHOUT_FEDERATION):
            return external
        shared = self.env['clio.reco.federation.selection'].sudo()._shared_contexts()
        peers = self._federation_sources(persons)
        # Fjärrbetygen gäller bok- och filmbetyg; andra sammanhang går inte att översätta.
        if not peers or set(contexts.ids) - set(shared):
            return external
        rows = self.env['clio.reco.federation.remote.rating'].sudo().search_read(
            [('peer_id', 'in', peers.ids), ('work_id.work_type_id', 'in', types.ids),
             ('person_id.has_identical_profile', '=', False),
             ('person_id.person_uid', 'not in', self._federation_local_uids())],
            ['person_id', 'work_id', 'score', 'scale_min', 'scale_max'], order='id')
        uids = self._federation_uids_by_person(rows)
        for row in rows:
            # Samma person-id hos två källor är samma människa.
            signals = external.setdefault(KEY_PREFIX + uids[row['person_id'][0]], {})
            score = self._five_point(row['score'], row['scale_min'], row['scale_max'])
            signals[row['work_id'][0]] = engine_core.Signal(score, 1.0, True)
        return external

    @api.model
    def _federation_sources(self, persons):
        """Man bidrar för att få: källor som alla i gruppen själva delar med."""
        sources = None
        for person in persons:
            recipients = person._reco_federation_recipients()
            sources = recipients if sources is None else sources & recipients
        return sources if sources is not None else self.env['clio.reco.federation.peer']

    @api.model
    def _federation_local_uids(self):
        """Person-id som finns här. Den som har konto i båda räknas bara en gång."""
        users = self.env['res.users'].sudo().with_context(active_test=False).search_read(
            [('reco_federation_uid', '!=', False)], ['reco_federation_uid'])
        return [user['reco_federation_uid'] for user in users]

    @api.model
    def _federation_uids_by_person(self, rows):
        people = self.env['clio.reco.federation.remote.person'].sudo().browse(
            sorted({row['person_id'][0] for row in rows}))
        return {person.id: person.person_uid for person in people}

    # ------------------------------------------------------------ mätning

    @api.model
    def _federation_measure(self, kind='book', tests_per_person=20):
        """Samma personer med och utan federation. Bara summor, inga enskilda.

        Körs av administratören i odoo shell:
        env['clio.reco.engine']._federation_measure('film')
        """
        users = self.env['res.users'].sudo().search(
            [('reco_federation_is_sharing', '=', True)]).filtered(
            lambda user: user._reco_federation_recipients())
        result = {'persons': len(users)}
        for label, is_without in (('without', True), ('with', False)):
            totals = dict.fromkeys(('twins', 'recommendations', 'tested', 'found'), 0)
            for user in users:
                engine = self.with_user(user).with_context(**{WITHOUT_FEDERATION: is_without})
                self._federation_measure_person(engine, kind, tests_per_person, totals)
            result[label] = totals
        _logger.info('clio_reco_federation: mätning %s %s', kind, result)
        return result

    @api.model
    def _federation_measure_person(self, engine, kind, tests_per_person, totals):
        answer = engine.recommend(engine.env.user, kind=kind)
        totals['twins'] += len(answer['twins'])
        totals['recommendations'] += len(answer['recommendations'])
        work_ids = engine.liked_work_ids(kind)[:tests_per_person]
        if not work_ids:
            return
        limit = engine._params(None).limit
        for test in engine.hidden_test(work_ids, kind=kind):
            totals['tested'] += 1
            totals['found'] += bool(test['position'] and test['position'] <= limit)
