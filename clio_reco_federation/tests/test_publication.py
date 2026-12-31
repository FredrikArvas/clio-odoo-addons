from unittest.mock import patch

from odoo.exceptions import AccessError
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tools import config

from ..controllers.api import RecoFederationApi
from ..models import federation_fetch

URL = '/reco/federation/v1/changes'


@tagged('post_install', '-at_install', 'clio_reco_federation')
class TestFederationPublication(HttpCase):
    """Utskickstabellen och gränssnittet. Påhittade verk och personer."""

    def setUp(self):
        super().setUp()
        env = self.env
        self.Publication = env['clio.reco.federation.publication']
        self.anna = new_test_user(env, login='anna@publication.test', groups='base.group_portal')
        self.peer, self.other = env['clio.reco.federation.peer'].create([
            {'name': 'Provrådgivaren', 'operator': 'Provbolaget'},
            {'name': 'Andra provet', 'operator': 'Annat bolag'}])
        self.works = env['clio.media.work'].create([
            {'name': f'Utskicksbok {number}', 'author': 'Karin Exempel',
             'work_type_id': env.ref('clio_media.work_type_book').id}
            for number in range(5)])
        self.ratings = env['clio.reco.rating'].create([
            {'work_id': work.id, 'context_id': env.ref('clio_reco.context_bokbetyg').id,
             'user_id': self.anna.id, 'score': 4, 'comment': 'hemlig kommentar'}
            for work in self.works])
        self.anna._reco_federation_set_sharing(True, self.peer)
        self.key = self.peer._new_api_key()

    def _changes(self, since=0, limit=500, peer=None):
        return self.Publication._changes(peer or self.peer, since, limit)[0]

    def _get(self, query='', key=None, secure=True):
        headers = {'Authorization': f'Bearer {key if key is not None else self.key}'}
        with patch.object(RecoFederationApi, '_is_secure', lambda controller: secure):
            return self.url_open(URL + query, headers=headers)

    def test_from_zero_gives_everything_shareable(self):
        self.assertEqual(self.Publication._publish(), 5)
        changes = self._changes()
        self.assertEqual([change['seq'] for change in changes], [1, 2, 3, 4, 5])
        self.assertEqual(set(changes[0]),
                         {'seq', 'id', 'deleted', 'person', 'work', 'score', 'scale'})
        self.assertNotIn('hemlig', str(changes))

    def test_only_the_approved_peer(self):
        self.Publication._publish()
        self.assertFalse(self._changes(peer=self.other))

    def test_nothing_new_gives_nothing(self):
        self.Publication._publish()
        self.assertEqual(self.Publication._publish(), 0)
        self.assertFalse(self._changes(since=5))

    def test_changed_rating_gets_new_number_and_keeps_id(self):
        self.Publication._publish()
        before = self._changes()
        self.ratings[0].score = 2
        self.assertEqual(self.Publication._publish(), 1)
        change, = self._changes(since=5)
        self.assertEqual((change['seq'], change['score']), (6, 2))
        self.assertIn(change['id'], [row['id'] for row in before])

    def _assert_all_deleted(self):
        self.Publication._publish()
        changes = self._changes(since=5)
        self.assertEqual(len(changes), 5)
        for change in changes:
            self.assertEqual(set(change), {'seq', 'id', 'deleted'})
            self.assertTrue(change['deleted'])
        rows = self.Publication.search([('peer_id', '=', self.peer.id)])
        self.assertFalse(any(rows.mapped('person_uid')), 'tömda rader')

    def test_withdrawal_empties_the_rows(self):
        self.Publication._publish()
        self.anna._reco_federation_set_sharing(False)
        self._assert_all_deleted()

    def test_deleted_works_cascade(self):
        self.Publication._publish()
        self.works.unlink()
        self._assert_all_deleted()

    def test_manual_database_change(self):
        self.Publication._publish()
        self.env.flush_all()
        self.env.cr.execute('DELETE FROM clio_reco_rating WHERE user_id = %s', [self.anna.id])
        self.env.invalidate_all()
        self._assert_all_deleted()

    def test_archived_peer_is_emptied(self):
        self.Publication._publish()
        self.peer.active = False
        self._assert_all_deleted()

    def test_shared_again_after_deletion(self):
        self.Publication._publish()
        self.anna._reco_federation_set_sharing(False)
        self.Publication._publish()
        self.anna._reco_federation_set_sharing(True, self.peer)
        self.assertEqual(self.Publication._publish(), 5)
        self.assertEqual(len([row for row in self._changes() if not row['deleted']]), 5)

    def test_api_pages(self):
        self.Publication._publish()
        first = self._get('?limit=3')
        self.assertEqual(first.status_code, 200)
        data = first.json()
        self.assertEqual((data['protocol'], data['next'], data['more']), (1, 3, True))
        self.assertTrue(data['database'] and data['epoch'])
        self.assertEqual(self._get('?limit=3').json(), data, 'samma anrop, samma svar')
        rest = self._get('?since=3&limit=3').json()
        self.assertEqual((len(rest['changes']), rest['next'], rest['more']), (2, 5, False))
        empty = self._get('?since=5').json()
        self.assertEqual((empty['changes'], empty['next'], empty['more']), ([], 5, False))

    def test_api_refuses(self):
        self.assertEqual(self._get(key='fel').status_code, 401)
        self.assertEqual(self._get(key='').status_code, 401)
        self.assertEqual(self._get(secure=False).status_code, 403)
        for query in ('?since=-1', '?since=x', '?limit=0', '?since=12345678901'):
            self.assertEqual(self._get(query).status_code, 400, query)
        self.peer.active = False
        self.assertEqual(self._get().status_code, 200)
        self.peer.action_revoke_api_key()
        self.assertEqual(self._get().status_code, 401)

    def test_api_revoked_and_replaced_key(self):
        new_key = self.peer._new_api_key()
        self.assertEqual(self._get().status_code, 401)
        self.assertEqual(self._get(key=new_key).status_code, 200)
        self.peer.action_revoke_api_key()
        self.assertEqual(self._get(key=new_key).status_code, 401)
        self.assertNotEqual(self.peer.api_key_hash, new_key)

    def test_api_plain_http_is_refused_without_patch(self):
        response = self.url_open(URL, headers={'Authorization': f'Bearer {self.key}'})
        self.assertEqual(response.status_code, 403)

    def test_api_https_through_proxy(self):
        """Utan lapp: så syns ett HTTPS-anrop som går via omvänd proxy."""
        if not config['proxy_mode']:
            self.skipTest('kräver proxy_mode')
        response = self.url_open(URL, headers={
            'Authorization': f'Bearer {self.key}', 'X-Forwarded-Proto': 'https',
            'X-Forwarded-Host': '127.0.0.1'})
        self.assertEqual(response.status_code, 200)

    def test_only_withdrawal_triggers_the_job(self):
        cron = self.env.ref('clio_reco_federation.ir_cron_publish')
        self.assertEqual((cron.interval_number, cron.interval_type), (1, 'days'))
        triggers = self.env['ir.cron.trigger'].sudo()
        before = triggers.search_count([('cron_id', '=', cron.id)])
        self.anna._reco_federation_set_sharing(True, self.peer + self.other)
        self.assertEqual(triggers.search_count([('cron_id', '=', cron.id)]), before)
        self.anna._reco_federation_set_sharing(True, self.peer)
        self.assertEqual(triggers.search_count([('cron_id', '=', cron.id)]), before + 1)

    def test_cron_runs(self):
        self.env.ref('clio_reco_federation.ir_cron_publish').ir_actions_server_id.run()
        self.assertEqual(len(self._changes()), 5)

    def test_api_log_and_limit(self):
        self.Publication._publish()
        with patch.object(federation_fetch, 'MAX_FETCHES_PER_HOUR', 2):
            self.assertEqual(self._get().status_code, 200)
            self.assertEqual(self._get('?since=5').status_code, 200)
            self.assertEqual(self._get().status_code, 429)
        log = self.env['clio.reco.federation.fetch'].search([('peer_id', '=', self.peer.id)])
        self.assertEqual(sorted(log.mapped('change_count')), [0, 5])

    def test_new_epoch(self):
        identity = self.env['clio.reco.federation.identity']
        before = identity._epoch()
        self.peer.action_new_epoch()
        self.assertNotEqual(identity._epoch(), before)

    def test_only_administrator_handles_keys(self):
        manager = new_test_user(
            self.env, login='chef@publication.test',
            groups='base.group_user,clio_reco.group_clio_reco_manager')
        peer = self.peer.with_user(manager)
        for action in (peer.action_create_api_key, peer.action_revoke_api_key,
                       peer.action_new_epoch):
            with self.assertRaises(AccessError):
                action()
        self.assertTrue(peer.has_api_key)

    def test_archived_peer_fetches_the_deletions(self):
        self.Publication._publish()
        self.peer.active = False
        self.assertNotIn(self.peer, self.anna.reco_federation_peer_ids)
        # Innan jobbet har körts finns inga raderingar att hämta: inget är bekräftat.
        self._get('?since=5')
        self.assertFalse(self.peer.deletions_fetched_date)
        self.Publication._publish()
        changes = self._get('?since=5').json()['changes']
        self.assertEqual([change['deleted'] for change in changes], [True] * 5)
        self.assertFalse(self.peer.deletions_fetched_date)
        self._get('?since=10')
        self.assertTrue(self.peer.deletions_fetched_date)

    def test_reopened_peer_needs_a_new_yes(self):
        self.peer.active = False
        self.peer.active = True
        self.assertFalse(self.anna._reco_federation_recipients())
        self.assertFalse(self.peer.deletions_fetched_date)

    def test_archiving_triggers_the_job(self):
        cron = self.env.ref('clio_reco_federation.ir_cron_publish')
        triggers = self.env['ir.cron.trigger'].sudo()
        before = triggers.search_count([('cron_id', '=', cron.id)])
        self.peer.active = False
        self.assertEqual(triggers.search_count([('cron_id', '=', cron.id)]), before + 1)

    def test_privacy_text_names_the_exception(self):
        text = self.url_open('/my/reco/privacy').text
        self.assertIn('med ett undantag som du själv väljer', text)
        self.assertNotIn('för deras egna ändamål.', text)
        self.assertIn('Betyg från andra Rådgivare', text)
        self.assertIn('bygger på ditt samtycke', text)
