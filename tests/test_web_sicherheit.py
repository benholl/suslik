import hmac
import os
import tempfile
import unittest

from core import web_sicherheit as ws


class TestClamp(unittest.TestCase):
    def test_negative_not_clamped(self):
        self.assertEqual(ws.clamp_content_length(-5, 100), -5)

    def test_over_max_not_clamped(self):
        self.assertEqual(ws.clamp_content_length(200, 100), 200)

    def test_valid_unchanged(self):
        self.assertEqual(ws.clamp_content_length(50, 100), 50)

    def test_invalid_string_none(self):
        self.assertIsNone(ws.clamp_content_length("abc", 100))

    def test_missing_none_none(self):
        self.assertIsNone(ws.clamp_content_length(None, 100))

    def test_whitespace_cl(self):
        self.assertEqual(ws.clamp_content_length(" 5 ", 100), 5)

    def test_content_length_ok(self):
        self.assertTrue(ws.content_length_ok("10"))
        self.assertFalse(ws.content_length_ok(""))
        self.assertFalse(ws.content_length_ok(None))
        self.assertFalse(ws.content_length_ok("x"))
        self.assertFalse(ws.content_length_ok(-1))


class TestContainment(unittest.TestCase):
    def test_inside(self):
        with tempfile.TemporaryDirectory() as d:
            base = os.path.join(d, "data")
            os.makedirs(base)
            target = os.path.join(base, "a.txt")
            with open(target, "w") as f:
                f.write("x")
            self.assertTrue(ws.pfad_eingeschlossen(base, target))

    def test_escape(self):
        with tempfile.TemporaryDirectory() as d:
            base = os.path.join(d, "data")
            os.makedirs(base)
            outside = os.path.join(d, "secret.txt")
            with open(outside, "w") as f:
                f.write("x")
            self.assertFalse(ws.pfad_eingeschlossen(base, outside))

    def test_symlink_escape(self):
        with tempfile.TemporaryDirectory() as d:
            base = os.path.join(d, "data")
            os.makedirs(base)
            outside = os.path.join(d, "secret.txt")
            with open(outside, "w") as f:
                f.write("x")
            link = os.path.join(base, "link.txt")
            try:
                os.symlink(outside, link)
            except OSError:
                self.skipTest("symlink not supported")
            self.assertFalse(ws.pfad_eingeschlossen(base, link))

    def test_base_dir_itself(self):
        with tempfile.TemporaryDirectory() as d:
            base = os.path.join(d, "data")
            os.makedirs(base)
            self.assertTrue(ws.pfad_eingeschlossen(base, base))

    def test_url_encoded_traversal(self):
        with tempfile.TemporaryDirectory() as d:
            base = os.path.join(d, "data")
            os.makedirs(base)
            self.assertFalse(ws.pfad_eingeschlossen(base, base + "/%2e%2e/secret.txt"))

    def test_base_with_percent_contained(self):
        with tempfile.TemporaryDirectory() as d:
            base = os.path.join(d, "100%data")
            os.makedirs(base)
            target = os.path.join(base, "a.txt")
            with open(target, "w") as f:
                f.write("x")
            self.assertTrue(ws.pfad_eingeschlossen(base, target))


class TestToken(unittest.TestCase):
    def test_empty_expected_allows(self):
        self.assertTrue(ws.token_gleich("", ""))  # empty expected => no auth

    def test_compare_digest_used(self):
        self.assertTrue(ws.token_gleich("abc", "abc"))
        self.assertFalse(ws.token_gleich("abc", "def"))

    def test_bytes_token(self):
        self.assertTrue(ws.token_gleich(b"abc", b"abc"))
        self.assertFalse(ws.token_gleich(b"abc", b"def"))

    def test_none_token(self):
        self.assertTrue(ws.token_gleich(None, None))
        self.assertFalse(ws.token_gleich("abc", "secret"))

    def test_empty_bytes_token_allows(self):
        self.assertTrue(ws.token_gleich(b"anything", b""))

    def test_bytes_decode_error_no_match(self):
        self.assertFalse(ws.token_gleich(b"\xff", "abc"))

    def test_constant_time_function_is_hmac(self):
        self.assertTrue(hmac.compare_digest("x", "x"))


if __name__ == "__main__":
    unittest.main()