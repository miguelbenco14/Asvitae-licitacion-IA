import os
import unittest
from pathlib import Path

from backend import db
from backend.server import parse_filters


@unittest.skipUnless(os.environ.get("ASVITAE_VERIFY_PLACSP"), "Requiere la base de la importación real inicial")
class OfficialBaselineTests(unittest.TestCase):
    def test_malpartida_de_caceres_496_2026(self):
        path = Path(os.environ["ASVITAE_VERIFY_PLACSP"])
        self.assertTrue(path.is_file())
        records = db.listing(path, parse_filters("q=496/2026"))["items"]
        record = next(
            item for item in records
            if item["entry_id"].endswith("/21110982")
        )
        history = db.detail(path, record["id"])["revisions"]
        snapshot = next(
            revision["snapshot"] for revision in history
            if revision["updated"].startswith("2026-12-14T14:07:")
        )
        self.assertEqual(snapshot["net_budget"], {"currency": "EUR", "value": "52535.77"})
        self.assertEqual(snapshot["deadline_date"], "2026-12-29")
        self.assertEqual(snapshot["deadline_time"], "23:59:00")
        self.assertEqual(snapshot["deadline_at"], "2026-12-29T22:59:00.000000+00:00")
        self.assertEqual(snapshot["status"], "PUB")
        self.assertIn("45316000", snapshot["cpvs"])
        self.assertTrue(any("PPT" in (doc["name"] or "") and doc["url"] for doc in snapshot["documents"]))
