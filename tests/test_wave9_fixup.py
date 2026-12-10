import os
import tempfile
import threading
import unittest
from unittest import mock

import anlernen
import verifyd


class TestCropDeleteScope(unittest.TestCase):
    def test_permission_error_does_not_abort_purge(self):
        with tempfile.TemporaryDirectory() as d:
            anlernen.DATA = d
            anlernen.ANLERN = os.path.join(d, "learn")
            anlernen.GES_PATH = os.path.join(anlernen.ANLERN, "gesichter.jsonl")
            anlernen.CROPS = os.path.join(anlernen.ANLERN, "crops")
            anlernen.UNB_PATH = os.path.join(anlernen.ANLERN, "unbekannte.jsonl")
            os.makedirs(anlernen.ANLERN, exist_ok=True)
            os.makedirs(anlernen.CROPS, exist_ok=True)
            for mid in ("a", "b"):
                with open(os.path.join(anlernen.CROPS, mid + ".jpg"), "wb") as f:
                    f.write(b"x")

            def fake_remove(path):
                if path.endswith("a.jpg"):
                    raise PermissionError("nope")
                return None

            fake_log = mock.MagicMock()
            with mock.patch("core.logbuch.logger", return_value=fake_log), \
                 mock.patch("anlernen.os.remove", side_effect=fake_remove):
                anlernen._pool_abzug_intern({"a", "b"})

            self.assertTrue(fake_log.error.called)
            # both crops were attempted
            self.assertEqual(fake_log.error.call_count, 1)


class TestStatistikToggle(unittest.TestCase):
    def test_none_created_when_enabled(self):
        svc = verifyd.Service.__new__(verifyd.Service)
        svc.cfg = {"mqtt": {"statistik": True}}
        svc._statistik = None
        svc._statistik_lock = threading.Lock()
        res = svc._statistik_sicherstellen()
        self.assertIsNotNone(res)
        self.assertIs(svc._statistik, res)

    def test_stays_none_when_disabled(self):
        svc = verifyd.Service.__new__(verifyd.Service)
        svc.cfg = {"mqtt": {"statistik": False}}
        svc._statistik = None
        svc._statistik_lock = threading.Lock()
        res = svc._statistik_sicherstellen()
        self.assertIsNone(res)
        self.assertIsNone(svc._statistik)


class TestWorkerProzessStopSignature(unittest.TestCase):
    def test_accepts_frist_s(self):
        import inspect
        sig = inspect.signature(verifyd.WorkerProzess.stop)
        self.assertIn("frist_s", sig.parameters)

    def test_atexit_no_hart_stop_when_graceful(self):
        svc = verifyd.Service.__new__(verifyd.Service)

        class Stub:
            def __init__(self):
                self.stopped = False

            def stop(self, frist_s=None):
                self.stopped = True
                return True

        svc._dienst_obj = Stub()
        svc._personwork_obj = Stub()
        svc._worker_gestoppt = False
        called = {"n": 0}

        def hart(quelle="x"):
            called["n"] += 1
            return 0

        svc.worker_hart_stoppen = hart
        svc.worker_stoppen_atexit()
        self.assertEqual(called["n"], 0)
        self.assertTrue(svc._dienst_obj.stopped)
        self.assertTrue(svc._personwork_obj.stopped)


if __name__ == "__main__":
    unittest.main()
