import base64
import urllib.error
from datetime import datetime, timedelta
from unittest.mock import patch

from odoo import fields
from odoo.tests import TransactionCase, tagged

from ..lib import openlibrary
from ..models import reco_cover
from .test_reco_tmdb import PNG

ISBN = '9789100000001'
MODULE = 'odoo.addons.clio_reco.models.reco_cover'


@tagged('post_install', '-at_install', 'clio_reco')
class TestRecoCover(TransactionCase):
    """Bokomslag från Open Library, utan nät. Endast påhittade böcker."""

    def setUp(self):
        super().setUp()
        self.works = self.env['clio.media.work']
        # I en kopia av prod ska bara testets egna böcker stå på tur.
        self.works._cover_pending().cover_state = 'found'
        self.works.search([('cover_checked_at', '!=', False)]).cover_checked_at = False
        self._daily(10)
        self.book = self._book('Påhittad bok', ISBN)

    def _daily(self, value):
        self.env['ir.config_parameter'].sudo().set_param(reco_cover.DAILY_PARAMETER, str(value))

    def _book(self, name, isbn, kind='book'):
        return self.works.create({
            'name': name, 'work_type_id': self.env.ref(f'clio_media.work_type_{kind}').id,
            'identifier_ids': [(0, 0, {'scheme': 'isbn', 'value': isbn})] if isbn else []})

    def _cron(self, found=None, cover=PNG, find_error=None, chance=0.0, books=15,
              is_daytime=True):
        result = {'side_effect': cover} if isinstance(cover, Exception) else {'return_value': cover}
        with patch.object(openlibrary, 'find_covers', return_value=found or {},
                          side_effect=find_error) as find, \
                patch.object(openlibrary, 'cover', **result), \
                patch.object(type(self.works), '_cover_is_daytime', return_value=is_daytime), \
                patch(f'{MODULE}.random.random', return_value=chance), \
                patch(f'{MODULE}.random.randint', return_value=books), \
                patch(f'{MODULE}.time.sleep') as self.sleep:
            self.works._cron_covers()
        return find

    def test_book_gets_cover_and_source(self):
        find = self._cron({ISBN: 42})
        find.assert_called_once_with([ISBN])
        self.assertEqual((self.book.cover_state, self.book.cover_url),
                         ('found', f'https://openlibrary.org/isbn/{ISBN}'))
        self.assertTrue(self.book.image_128)
        self.assertNotIn(self.book, self.works._cover_pending())

    def test_off_by_default(self):
        for value in ('', '0', 'många'):
            self._daily(value)
            self._cron({ISBN: 42}).assert_not_called()
        self.assertFalse(self.book.cover_state)

    def test_daily_limit_holds_over_several_runs(self):
        self._daily(2)
        others = [self._book(f'Påhittad bok {n}', f'978910000001{n}') for n in range(3)]
        self._cron()
        self._cron().assert_not_called()
        self.assertEqual([w.cover_state for w in [self.book] + others],
                         ['missing', 'missing', False, False])

    def test_runs_are_irregular(self):
        self._cron({ISBN: 42}, chance=0.9).assert_not_called()
        self._book('Påhittad bok två', '9789100000012')
        find = self._cron({ISBN: 42}, books=1)
        find.assert_called_once_with([ISBN])
        low, high = reco_cover.PAUSE
        self.sleep.assert_called_once()
        self.assertTrue(low <= self.sleep.call_args.args[0] <= high)

    def test_only_daytime_in_swedish_time(self):
        self._cron({ISBN: 42}, is_daytime=False).assert_not_called()
        for month, hour, expected in ((1, 6, False), (1, 7, True), (1, 18, True), (1, 19, False),
                                      (7, 5, False), (7, 6, True), (7, 18, False)):
            self.assertEqual(self.works._cover_is_daytime(datetime(2027, month, 4, hour, 30)),
                             expected, f'månad {month}, {hour}.30 UTC')

    def test_time_limit_leaves_the_rest_in_queue(self):
        with patch.object(reco_cover, 'MAX_SECONDS', -1):
            self._cron({ISBN: 42})
        self.assertIn(self.book, self.works._cover_pending())

    def test_own_image_is_never_overwritten(self):
        self.book.image_1920 = base64.b64encode(PNG)
        self._cron({ISBN: 42}).assert_not_called()
        self.assertFalse(self.book.cover_url)

    def test_replaced_image_loses_its_source(self):
        self._cron({ISBN: 42})
        self.book.image_1920 = base64.b64encode(PNG)
        self.assertFalse(self.book.cover_url)

    def test_removed_cover_does_not_come_back(self):
        self._cron({ISBN: 42})
        self.book.image_1920 = False
        self.assertNotIn(self.book, self.works._cover_pending())

    def test_missing_is_retried_later_or_with_new_isbn(self):
        self._cron()
        self.assertEqual(self.book.cover_state, 'missing')
        self.assertNotIn(self.book, self.works._cover_pending())
        self.book.cover_checked_at = fields.Datetime.now() - timedelta(days=181)
        self.assertIn(self.book, self.works._cover_pending())
        self.book.cover_checked_at = fields.Datetime.now()
        self.book.identifier_ids = [(0, 0, {'scheme': 'isbn', 'value': '9789100000009'})]
        self.assertIn(self.book, self.works._cover_pending())

    def test_films_and_books_without_isbn_are_left_alone(self):
        film = self._book('Påhittad film', '9789100000005', kind='film')
        bare = self._book('Påhittad bok utan nummer', None)
        self.assertFalse((film | bare) & self.works._cover_pending())

    def test_network_error_leaves_book_in_queue(self):
        with self.assertLogs(MODULE, 'WARNING'):
            self._cron(find_error=OSError('nät'))
        self.assertIn(self.book, self.works._cover_pending())

    def test_refusal_stops_the_run_but_keeps_finished_books(self):
        bare = self._book('Påhittad bok utan omslag', '9789100000012')
        last = self._book('Påhittad bok sist', '9789100000013')
        self.book.cover_state = 'found'
        refusal = urllib.error.HTTPError('https://example.org', 429, 'nej', {}, None)
        with self.assertLogs(MODULE, 'WARNING'):
            self._cron({'9789100000013': 42}, cover=refusal)
        self.assertEqual((bare.cover_state, last.cover_state), ('missing', False))

    def test_broken_cover_does_not_block_the_queue(self):
        broken = urllib.error.HTTPError('https://example.org', 500, 'fel', {}, None)
        for cover in (broken, b'\xff\xd8\xff' + b'0' * 2000):
            self.book.cover_state = False
            self.book.cover_checked_at = False
            with self.assertLogs(MODULE, 'WARNING'):
                self._cron({ISBN: 42}, cover=cover)
            self.assertEqual(self.book.cover_state, 'missing')
            self.assertFalse(self.book.image_1920)
