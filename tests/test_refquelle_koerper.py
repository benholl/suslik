import json
import os
import tempfile
import unittest

from core.refquelle import koerper as _k


class TestBodyImageContainment(unittest.TestCase):
    def _setup(self, d, rid, make_file):
        data = os.path.join(d, "data")
        drawer = os.path.join(data, "refquelle", "koerperbilder")
        os.makedirs(drawer, exist_ok=True)
        make_file(drawer, rid)
        with open(os.path.join(drawer, "koerperbilder.jsonl"), "w") as f:
            f.write(json.dumps({"art": "bild", "bild_id": rid, "ort": "refquelle", "ereignis": "ev1"}) + "\n")
        return {"data_dir": data}, rid

    def test_normal_read(self):
        rid = "a" * 64

        def make_file(drawer, rid):
            with open(os.path.join(drawer, rid + ".png"), "wb") as f:
                f.write(b"PNGDATA")

        with tempfile.TemporaryDirectory() as d:
            cfg, rid = self._setup(d, rid, make_file)
            self.assertEqual(_k.body_image(cfg, rid), b"PNGDATA")

    def test_symlink_escape_returns_none(self):
        rid = "b" * 64

        def make_file(drawer, rid):
            outside = os.path.join(os.path.dirname(os.path.dirname(drawer)), "secret.png")
            with open(outside, "wb") as f:
                f.write(b"SECRET")
            try:
                os.symlink(outside, os.path.join(drawer, rid + ".png"))
            except OSError:
                raise

        with tempfile.TemporaryDirectory() as d:
            try:
                os.symlink  # availability
            except Exception:
                self.skipTest("symlink not supported")
            data = os.path.join(d, "data")
            drawer = os.path.join(data, "refquelle", "koerperbilder")
            os.makedirs(drawer, exist_ok=True)
            outside = os.path.join(d, "secret.png")
            with open(outside, "wb") as f:
                f.write(b"SECRET")
            link = os.path.join(drawer, rid + ".png")
            try:
                os.symlink(outside, link)
            except OSError:
                self.skipTest("symlink not supported")
            with open(os.path.join(drawer, "koerperbilder.jsonl"), "w") as f:
                f.write(json.dumps({"art": "bild", "bild_id": rid, "ort": "refquelle", "ereignis": "ev1"}) + "\n")
            cfg = {"data_dir": data}
            self.assertIsNone(_k.body_image(cfg, rid))

    def test_unknown_id_returns_none(self):
        with tempfile.TemporaryDirectory() as d:
            data = os.path.join(d, "data")
            os.makedirs(os.path.join(data, "refquelle", "koerperbilder"), exist_ok=True)
            cfg = {"data_dir": data}
            self.assertIsNone(_k.body_image(cfg, "c" * 64))


if __name__ == "__main__":
    unittest.main()
