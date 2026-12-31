from odoo.tests import TransactionCase, tagged

from ..models import clio_media_work_reco as reco

SWEDISH = '9789100000018'
FOREIGN = '9780300000007'
TEMPLATE = 'https://shop.example/bok/{isbn}'


@tagged('post_install', '-at_install', 'clio_reco')
class TestRecoShopLink(TransactionCase):
    """Köplänk ur ISBN. Endast påhittade böcker och en påhittad butik."""

    def setUp(self):
        super().setUp()
        self._template(TEMPLATE, 'Provbutiken')

    def _template(self, template, name=False):
        config = self.env['ir.config_parameter'].sudo()
        config.set_param(reco.LINK_TEMPLATE_PARAMETER, template)
        config.set_param(reco.LINK_NAME_PARAMETER, name)

    def _work(self, *isbns, kind='book', **values):
        return self.env['clio.media.work'].create(dict(
            values, name='Påhittad bok',
            work_type_id=self.env.ref(f'clio_media.work_type_{kind}').id,
            identifier_ids=[(0, 0, {'scheme': 'isbn', 'value': v}) for v in isbns]))

    def _link(self, work):
        extra = work._book_extra()
        return extra['shop_url'], extra['shop_name']

    def test_link_prefers_swedish_edition(self):
        work = self._work(FOREIGN, SWEDISH)
        self.assertEqual(self._link(work), (f'https://shop.example/bok/{SWEDISH}', 'Provbutiken'))

    def test_link_in_encoded_tracking_url(self):
        self._template('https://track.example/c?url=https%3A%2F%2Fshop.example%2F{isbn}')
        self.assertEqual(self._link(self._work(FOREIGN)),
                         (f'https://track.example/c?url=https%3A%2F%2Fshop.example%2F{FOREIGN}',
                          'bokhandeln'))

    def test_manual_link_goes_first(self):
        work = self._work(SWEDISH, shop_url='https://annan.example/1', shop_name='Annan')
        self.assertEqual(self._link(work), ('https://annan.example/1', 'Annan'))

    def test_no_link_without_template(self):
        self._template(False)
        self.assertFalse(self._link(self._work(SWEDISH))[0])

    def test_no_link_without_usable_isbn(self):
        self.assertFalse(self._link(self._work())[0])
        self.assertFalse(self._link(self._work('9100000001'))[0])

    def test_no_link_for_film(self):
        self.assertFalse(self._link(self._work(SWEDISH, kind='film'))[0])

    def test_bad_template_gives_no_link(self):
        for template in ('http://shop.example/{isbn}', 'https://shop.example/bok'):
            self._template(template)
            with self.assertLogs(reco._logger, 'WARNING'):
                self.assertFalse(self._link(self._work(SWEDISH if 'http:' in template else FOREIGN))[0])
