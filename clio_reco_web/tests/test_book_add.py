import re
from unittest.mock import patch

from odoo.addons.clio_reco.lib import libris
from odoo.tests import HttpCase, tagged

PASSWORD = 'reco-libris-test-pw'
ISBN = '9789100000025'
ROW = {'isbn': ISBN, 'title': 'Zzlibrisbok', 'author': 'Pelle Påhittad', 'year': 2001}


@tagged('post_install', '-at_install', 'clio_reco_web')
class TestRecoBookAdd(HttpCase):
    """Lägg till en bok ur Libris, utan nät. Endast påhittade böcker."""

    def setUp(self):
        super().setUp()
        self.anna = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Anna Bok', 'login': 'anna@libris.test', 'password': PASSWORD,
            'group_ids': [(6, 0, self.env.ref('base.group_portal').ids)]})
        self.book_type = self.env.ref('clio_media.work_type_book')
        self.hits = [dict(ROW)]
        for name, value in {'search': lambda term: self.hits,
                            'book': lambda isbn: dict(ROW) if isbn == ISBN else None}.items():
            patcher = patch.object(libris, name, side_effect=value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.authenticate(self.anna.login, PASSWORD)

    def _page(self):
        return self.url_open('/my/reco/rate?kind=book&q=Zz').text

    def _add(self, **data):
        token = re.search(r'name="csrf_token" value="([^"]+)"', self._page()).group(1)
        return self.url_open('/my/reco/book/add', data=dict(data, q='Zz', csrf_token=token))

    def _books(self):
        return self.env['clio.media.work'].search([('name', '=', 'Zzlibrisbok')])

    def test_search_offers_hit_without_creating_it(self):
        self.assertIn(f'answer_{ISBN}', self._page())
        self.assertFalse(self._books())

    def test_answer_adds_the_book_once(self):
        response = self._add(shown=ISBN, **{f'answer_{ISBN}': '4'})
        self._add(shown=ISBN, **{f'answer_{ISBN}': '5'})
        book = self._books()
        self.assertEqual(len(book), 1)
        self.assertEqual(book.identifier_ids.mapped('value'), [ISBN])
        self.assertEqual(self.env['clio.reco.rating'].search(
            [('user_id', '=', self.anna.id)]).mapped('score'), [5])
        self.assertNotIn(f'answer_{ISBN}', response.text)

    def test_known_book_gets_the_isbn_instead_of_a_copy(self):
        book = self.env['clio.media.work'].create({
            'name': 'Zzlibrisbok: en roman', 'author': 'Pelle Påhittad',
            'work_type_id': self.book_type.id})
        self.assertNotIn(f'answer_{ISBN}', self._page())
        work = self.env['clio.reco.book.search']._add(ISBN)
        self.assertEqual(work, book)
        self.assertEqual(book.identifier_ids.mapped('value'), [ISBN])

    def test_unanswered_and_unknown_add_nothing(self):
        self._add(shown=ISBN)
        self._add(shown='9789100000032,skräp', answer_9789100000032='4', **{'answer_skräp': '4'})
        self.assertFalse(self._books())

    def test_blocked_title_is_not_offered(self):
        self.env['clio.reco.blocked'].create(
            {'name': 'Zzlibrisbok', 'work_type_id': self.book_type.id})
        self.assertNotIn(f'answer_{ISBN}', self._page())

    def test_source_down_is_told_to_the_reader(self):
        with patch.object(libris, 'search', side_effect=OSError):
            self.assertIn('Det går inte att nå Libris', self._page())
