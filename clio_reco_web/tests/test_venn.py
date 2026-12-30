import html
import json
import re

from odoo.exceptions import AccessError
from odoo.tests import HttpCase, tagged

PASSWORD = 'reco-venn-test-pw'


@tagged('post_install', '-at_install', 'clio_reco_web')
class TestRecoVenn(HttpCase):
    """vera och bo delar grupp; ute står utanför."""

    def setUp(self):
        super().setUp()
        env = self.env

        def user(key, name):
            return env['res.users'].with_context(no_reset_password=True).create({
                'name': name, 'login': f'{key}@venn.test', 'password': PASSWORD,
                'group_ids': [(6, 0, env.ref('base.group_portal').ids)]})

        self.vera = user('vera', 'Vera Venn')
        self.bo = user('bo', 'Bo Venn')
        self.ute = user('ute', 'Ute Venn')
        env['clio.reco.group'].create(
            {'name': 'Vennfamilj', 'member_ids': [(6, 0, (self.vera | self.bo).ids)]})
        Genre = env['clio.media.genre']
        self.thriller = Genre.search([('name', '=ilike', 'Thriller')], limit=1) \
            or Genre.create({'name': 'Thriller'})
        film = env.ref('clio_media.work_type_film')
        context = env.ref('clio_reco.context_filmbetyg')

        def work(name, genres):
            return env['clio.media.work'].create({
                'name': name, 'work_type_id': film.id, 'genre_ids': [(6, 0, genres.ids)]})

        self.both = work('Båda gillar', self.thriller)
        self.only_bo = work('Bara Bo', self.thriller)
        self.low = work('Lågt betyg', self.thriller)
        self.seen = work('Sedd utan betyg', self.thriller)
        self.plain = work('Utan genre', Genre)
        for person, rated, score in (
                (self.vera, self.both, 5), (self.bo, self.both, 4), (self.bo, self.only_bo, 5),
                (self.vera, self.low, 3), (self.vera, self.plain, 5)):
            env['clio.reco.rating'].create({
                'work_id': rated.id, 'context_id': context.id, 'user_id': person.id,
                'score': score, 'origin': 'import'})
        env['clio.reco.reading'].create(
            {'user_id': self.vera.id, 'work_id': self.seen.id, 'status': 'read'})

    def _data(self):
        return self.env['clio.reco.venn']._data(self.vera, self.bo, 'film')

    def test_other_titles_are_hidden_without_consent(self):
        data = self._data()
        self.assertFalse(data['other']['shares'])
        self.assertEqual([(i['t'], i['other']) for i in data['items']], [('Båda gillar', False)])

    def test_likes_are_grouped_when_shared(self):
        self.bo.reco_show_likes = True
        data = self._data()
        self.assertEqual(
            [(i['t'], i['me'], i['other']) for i in data['items']],
            [('Bara Bo', False, True), ('Båda gillar', True, True)])
        self.assertEqual(data['genres'], ['Deckare & thriller'])
        self.assertEqual(data['without_genre'], 1)

    def test_outsider_cannot_be_compared(self):
        with self.assertRaises(AccessError):
            self.env['clio.reco.venn']._data(self.vera, self.ute, 'film')

    def test_opted_out_is_not_a_partner(self):
        self.bo.reco_is_opted_out = True
        self.assertFalse(self.env['clio.reco.venn']._partners(self.vera))

    def test_page_ignores_outsider_in_address(self):
        self.ute.reco_show_likes = True
        self.authenticate(self.vera.login, PASSWORD)
        page = self.url_open(f'/my/reco/meet?media=film&with={self.ute.id}')
        self.assertEqual(page.status_code, 200)
        raw = re.search(r'data-venn="([^"]*)"', page.text).group(1)
        self.assertEqual(json.loads(html.unescape(raw))['other']['name'], 'Bo Venn')

    def test_profile_turns_sharing_on_and_off(self):
        self.authenticate(self.vera.login, PASSWORD)
        page = self.url_open('/my/reco/profile')
        token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
        self.url_open('/my/reco/profile', data={'csrf_token': token, 'share': '1', 'show_likes': '1'})
        self.assertTrue(self.vera.reco_show_likes)
        self.url_open('/my/reco/profile', data={'csrf_token': token, 'share': '1'})
        self.assertFalse(self.vera.reco_show_likes)
