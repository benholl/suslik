import os
import tempfile
import unittest
from unittest import mock

import anlernen


class TestProgressFileSurvivesException(unittest.TestCase):
    def test_progress_file_kept_on_failure(self):
        with tempfile.TemporaryDirectory() as d:
            qs_path = os.path.join(d, "bestandsqs_laufstand.json")
            anlernen.ANLERN = d
            anlernen.QS_LAUF_PATH = qs_path
            # ensure dir
            os.makedirs(d, exist_ok=True)
            with mock.patch("anlernen.pruefe_referenzen", side_effect=RuntimeError("boom")):
                try:
                    anlernen.pruefe_referenzen_lauf()
                except RuntimeError:
                    pass
            self.assertTrue(os.path.exists(qs_path))
            import json
            data = json.load(open(qs_path))
            self.assertIn("fehler", data)

    def test_progress_file_removed_on_success(self):
        with tempfile.TemporaryDirectory() as d:
            qs_path = os.path.join(d, "bestandsqs_laufstand.json")
            anlernen.ANLERN = d
            anlernen.QS_LAUF_PATH = qs_path
            os.makedirs(d, exist_ok=True)
            with open(qs_path, "w") as f:
                f.write("{}")
            with mock.patch("anlernen.pruefe_referenzen", return_value={"ok": True}):
                anlernen.pruefe_referenzen_lauf()
            self.assertFalse(os.path.exists(qs_path))


if __name__ == "__main__":
    unittest.main()
