import os
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

from ..lib import tmdb

PNG = (b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00'
       b'\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xcf\xc0\xf0\x1f\x00\x05\x00\x01\xff\x89\x99=\x1d'
       b'\x00\x00\x00\x00IEND\xaeB`\x82')


@tagged('post_install', '-at_install', 'clio_reco')
class TestRecoTmdb(TransactionCase):
    """Uppslagningen mot TMDB, utan nät. Endast påhittade titlar."""

    def setUp(self):
        super().setUp()
        self.works = self.env['clio.media.work']
        self.film = self.works.create(
            {'name': 'Påhittad film', 'work_type_id': self.env.ref('clio_media.work_type_film').id})

    def _cron(self, answer):
        with patch.dict(os.environ, {'TMDB_API_KEY': 'testnyckel'}), \
                patch.object(tmdb, 'lookup', return_value=answer) as lookup, \
                patch.object(tmdb, 'poster', return_value=PNG), \
                patch.object(type(self.env['ir.cron']), '_commit_progress', return_value=1.0):
            self.works._cron_tmdb()
        return lookup

    def test_found_work_gets_title_and_poster_but_keeps_its_name(self):
        self._cron({'tmdb_id': 7, 'title_en': 'Invented Film',
                    'overview': 'Om <b> skog.', 'creators': 'Vera Skog',
                    'genres': ['Påhittad genre'], 'votes': 12, 'is_blocked': False, 'poster_path': '/x.png'})
        self.assertEqual((self.film.genre_ids.mapped('name'), self.film.tmdb_votes),
                         (['Påhittad genre'], 12))
        self.assertEqual(self.film.tmdb_url, 'https://www.themoviedb.org/movie/7')
        self.assertEqual(self.film.author, 'Vera Skog')
        self.assertIn('Om &lt;b&gt; skog.', self.film.description)
        self.assertEqual((self.film.name, self.film.title_en, self.film.tmdb_state),
                         ('Påhittad film', 'Invented Film', 'found'))
        self.assertTrue(self.film.image_128)
        self.assertNotIn(self.film, self.works._tmdb_pending())

    def test_missing_work_is_retried_after_manual_id(self):
        self._cron(None)
        self.assertEqual(self.film.tmdb_state, 'missing')
        self.film.tmdb_id = 9
        self.assertIn(self.film, self.works._tmdb_pending())

    def test_books_are_left_alone(self):
        book = self.works.create(
            {'name': 'Påhittad bok', 'work_type_id': self.env.ref('clio_media.work_type_book').id})
        self.assertNotIn(book, self.works._tmdb_pending())

    def test_no_key_does_nothing(self):
        with patch.dict(os.environ, {'TMDB_API_KEY': ''}), patch.object(tmdb, 'lookup') as lookup:
            self.works._cron_tmdb()
        lookup.assert_not_called()

    def test_own_description_is_kept(self):
        self.film.description = '<p>Egen text</p>'
        self.film.author = 'Eget namn'
        self._cron({'tmdb_id': 7, 'title_en': 'Invented Film', 'overview': 'Från TMDB',
                    'creators': 'Vera Skog', 'genres': [], 'votes': 0, 'is_blocked': False, 'poster_path': ''})
        self.assertEqual(self.film.author, 'Eget namn')
        self.assertIn('Egen text', self.film.description)
        self.assertNotIn('Från TMDB', self.film.description)

    def test_genre_is_reused_whatever_the_case(self):
        importer = self.env['clio.reco.import']
        first = importer._genre('Påhittad Fiktion')
        self.assertEqual(importer._genre('påhittad fiktion'), first)

    def test_blocked_keyword_deletes_the_work(self):
        self._cron({'tmdb_id': 7, 'title_en': '', 'overview': '', 'creators': '', 'genres': [],
                    'votes': 1, 'is_blocked': True, 'poster_path': ''})
        self.assertFalse(self.film.exists())
        blocked = self.env['clio.reco.blocked'].search([('name', '=', 'Påhittad film')])
        self.assertEqual(len(blocked), 1)
