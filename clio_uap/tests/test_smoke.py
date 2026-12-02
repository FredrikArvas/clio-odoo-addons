from odoo.tests.common import TransactionCase
from odoo.tests import tagged


@tagged("post_install", "-at_install")
class TestSmokeClioUap(TransactionCase):
    """Smoke test — clio_uap: encounter, source, witness, verification."""

    def setUp(self):
        super().setUp()
        self.Encounter = self.env["uap.encounter"]
        self.Source = self.env["uap.source"]
        self.Witness = self.env["uap.witness"]
        self.Verification = self.env["uap.verification"]

    def test_models_registered(self):
        for m in ["uap.encounter", "uap.source", "uap.witness", "uap.verification"]:
            self.assertIn(m, self.env)

    def test_create_encounter(self):
        enc = self.Encounter.create({"encounter_id": "SWE_TEST_0001"})
        self.assertTrue(enc.id)
        self.assertEqual(enc.encounter_id, "SWE_TEST_0001")
        self.assertTrue(enc.encounter_guid)  # default lambda

    def test_encounter_id_required(self):
        with self.assertRaises(Exception):
            self.Encounter.create({"title_en": "Utan ID"})

    def test_create_source(self):
        src = self.Source.create({
            "name": "Testkälla",
            "source_type": "news",
        })
        self.assertTrue(src.id)

    def test_create_witness(self):
        w = self.Witness.create({"name": "Vittne A"})
        self.assertTrue(w.id)

    def test_create_verification(self):
        enc = self.Encounter.create({"encounter_id": "SWE_TEST_0002"})
        v = self.Verification.create({
            "name": "Verifiering 1",
            "encounter_id": enc.id,
            "change_date": "2024-01-01",
        })
        self.assertTrue(v.id)
        self.assertEqual(v.encounter_id.id, enc.id)

    def _make_article(self, url):
        return self.env["clio.media.article"].create({
            "url": url,
            "title": "Poddavsnitt " + url[-1],
        })

    def test_passage_position_label(self):
        enc = self.Encounter.create({"encounter_id": "VIGIL_TEST_0001"})
        article = self._make_article("https://example.test/pod/a")
        passage = self.env["uap.encounter.passage"].create({
            "encounter_id": enc.id,
            "article_id": article.id,
            "start_seconds": 2535,
            "end_seconds": 3010,
            "source_role": "first_hand",
            "created_by": "vigil",
        })
        self.assertEqual(passage.position_label, "00:42:15–00:50:10")
        self.assertEqual(enc.passage_ids, passage)

    def test_passage_text_source_label(self):
        enc = self.Encounter.create({"encounter_id": "VIGIL_TEST_0002"})
        article = self._make_article("https://example.test/pod/b")
        passage = self.env["uap.encounter.passage"].create({
            "encounter_id": enc.id,
            "article_id": article.id,
        })
        self.assertEqual(passage.position_label, "text")
        self.assertEqual(passage.source_role, "first_hand")

    def test_passage_requires_article(self):
        enc = self.Encounter.create({"encounter_id": "VIGIL_TEST_0003"})
        with self.assertRaises(Exception):
            self.env["uap.encounter.passage"].create({"encounter_id": enc.id})

    def test_article_with_two_encounters_is_flagged(self):
        article = self._make_article("https://example.test/pod/c")
        enc_a = self.Encounter.create({"encounter_id": "VIGIL_TEST_0004"})
        self.assertFalse(article.has_multiple_encounters)
        article.encounter_ids = [(4, enc_a.id)]
        self.assertFalse(article.has_multiple_encounters)
        enc_b = self.Encounter.create({"encounter_id": "VIGIL_TEST_0005"})
        article.encounter_ids = [(4, enc_b.id)]
        self.assertTrue(article.has_multiple_encounters)
