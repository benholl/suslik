import json
import os
import tempfile
import unittest

import verifyd


class TestLiveGuardsAktiv(unittest.TestCase):
    def _store(self, tmp, guards):
        p = os.path.join(tmp, "config", "config.json")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            json.dump({"live": {"guards": guards}}, f)

    def test_none_enabled(self):
        d = tempfile.mkdtemp()
        cfg = {"data_dir": d}
        self._store(d, {})
        self.assertFalse(verifyd._live_guards_aktiv(cfg))

    def test_string_false_not_enabled(self):
        d = tempfile.mkdtemp()
        cfg = {"data_dir": d}
        self._store(d, {"cam1": {"enabled": "false"}})
        self.assertFalse(verifyd._live_guards_aktiv(cfg))

    def test_one_enabled(self):
        d = tempfile.mkdtemp()
        cfg = {"data_dir": d}
        self._store(d, {"cam1": {"enabled": True}})
        self.assertTrue(verifyd._live_guards_aktiv(cfg))


if __name__ == "__main__":
    unittest.main()
