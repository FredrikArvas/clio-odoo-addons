from odoo.exceptions import UserError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install', 'clio_reco')
class TestRecoOptOut(TransactionCase):
    """Den som valt att inte delta syns inte i andras förslag, kö eller statistik."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.anna, cls.bo, cls.cia = [
            new_test_user(env, login=f'{name}@optout.test', groups='base.group_portal')
            for name in ('anna', 'bo', 'cia')]
        env['clio.reco.group'].create(
            {'name': 'Valfamilj', 'member_ids': [(6, 0, (cls.anna | cls.bo | cls.cia).ids)]})
        cls.work = env['clio.media.work'].create(
            {'name': 'Valbok', 'work_type_id': env.ref('clio_media.work_type_book').id})
        for reader in (cls.bo, cls.cia):
            env['clio.reco.reading'].create(
                {'user_id': reader.id, 'work_id': cls.work.id, 'status': 'read'})
            env['clio.reco.rating'].create({
                'user_id': reader.id, 'work_id': cls.work.id, 'score': 5,
                'context_id': env.ref('clio_reco.context_bokbetyg').id})

    def _queue(self):
        queue = self.env['clio.reco.queue'].with_user(self.anna)
        return [row['work_id'] for row in queue._queue(self.anna)]

    def _stat_count(self):
        self.env.flush_all()
        return self.env['clio.reco.rating.stat'].search(
            [('work_id', '=', self.work.id)]).rating_count

    def test_default_is_participating(self):
        self.assertFalse(self.bo.reco_is_opted_out)
        self.assertEqual(self._queue(), [self.work.id])
        self.assertEqual(self._stat_count(), 2)

    def test_opted_out_is_left_out_everywhere(self):
        self.bo.reco_is_opted_out = True
        self.assertNotIn(self.bo, self.env['clio.reco.group']._comparable_users(self.anna))
        self.assertEqual(self._queue(), [])
        self.assertEqual(self._stat_count(), 1)

    def test_opted_out_cannot_be_selected_by_others(self):
        self.bo.reco_is_opted_out = True
        engine = self.env['clio.reco.engine']
        with self.assertRaises(UserError):
            engine.with_user(self.anna).recommend(
                self.anna | self.bo.with_user(self.anna))

    def test_opted_out_still_gets_own_recommendations(self):
        self.anna.reco_is_opted_out = True
        result = self.env['clio.reco.engine'].with_user(self.anna).recommend(
            self.anna.with_user(self.anna))
        self.assertEqual(result['stats']['comparable'], 2)
