from odoo.tests import TransactionCase, tagged

from ..models.federation_matcher import AMBIGUOUS, FOUND, MISSING


@tagged('post_install', '-at_install', 'clio_reco_federation')
class TestFederationMatching(TransactionCase):
    """Påhittade verk: titlarna börjar med 'Federa' för att inte krocka med annan data."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.matcher = cls.env['clio.reco.federation.matcher']

    def _work(self, name, code='book', author=False, isbn=None, **values):
        work = self.env['clio.media.work'].create({
            'name': name, 'author': author,
            'work_type_id': self.env.ref(f'clio_media.work_type_{code}').id, **values})
        if isbn:
            self.env['clio.media.work.identifier'].create(
                {'work_id': work.id, 'scheme': 'isbn', 'value': isbn})
        return work

    def _match(self, **keys):
        work, status = self.matcher._match_works([{'type': 'book', **keys}])[0]
        return work, status

    def test_same_isbn_other_title_is_found(self):
        work = self._work('Federa havet', isbn='0306406152')
        self.assertEqual(self._match(isbn=['9780306406157'], titles=['Federa the sea']),
                         (work, FOUND))

    def test_same_title_other_author_is_not_found(self):
        self._work('Federa natten', author='Karin Exempel')
        self.assertEqual(self._match(titles=['Federa natten'], author='Lars Annan')[1], MISSING)

    def test_title_and_author_in_either_order(self):
        work = self._work('Federa vintern', author='Exempel, Karin')
        self.assertEqual(self._match(titles=['Federa vintern'], author='Karin Exempel'),
                         (work, FOUND))

    def test_two_candidates_give_no_automatic_hit(self):
        self._work('Federa dubbel', author='Karin Exempel')
        self._work('Federa dubbel', author='K. Exempel')
        found, status = self._match(titles=['Federa dubbel'], author='Karin Exempel')
        self.assertFalse(found)
        self.assertEqual(status, AMBIGUOUS)

    def test_ambiguous_isbn_does_not_fall_back_to_title(self):
        self._work('Federa ett', author='Karin Exempel', isbn='9780306406157')
        self._work('Federa två', isbn='9780804429573')
        self.assertEqual(self._match(isbn=['9780306406157', '9780804429573'],
                                     titles=['Federa ett'], author='Karin Exempel')[1],
                         AMBIGUOUS)

    def test_translation_without_common_key_waits(self):
        self._work('Federa stenen', author='Karin Exempel')
        self.assertEqual(self._match(titles=['Federa the stone'], author='Karin Exempel')[1],
                         MISSING)

    def test_tmdb_is_per_type(self):
        film = self._work('Federa filmen', code='film', tmdb_id=990000001)
        series = self._work('Federa serien', code='series', tmdb_id=990000001)
        matched = self.matcher._match_works(
            [{'type': 'film', 'tmdb': 990000001}, {'type': 'series', 'tmdb': 990000001}])
        self.assertEqual(matched, [(film, FOUND), (series, FOUND)])

    def test_other_tmdb_number_is_another_film(self):
        self._work('Federa remake', code='film', author='Karin Exempel', tmdb_id=990000002)
        self.assertEqual(self._match(type='film', tmdb=990000003, titles=['Federa remake'],
                                     author='Karin Exempel')[1], MISSING)

    def test_keys_of_a_work_find_the_work(self):
        work = self._work('Federa runt', author='Karin Exempel', isbn='030640615-2')
        keys = self.matcher._work_keys(work)
        self.assertEqual(keys['isbn'], ['9780306406157'])
        self.assertEqual(self.matcher._match_works([keys]), [(work, FOUND)])

    def test_malformed_keys_from_outside_are_missing(self):
        broken = [None, 'x', {}, {'type': ['book']}, {'type': 'book', 'tmdb': '1', 'isbn': 'x',
                                                      'titles': 'x', 'author': 5}]
        self.assertEqual([status for _work, status in self.matcher._match_works(broken)],
                         [MISSING] * len(broken))
