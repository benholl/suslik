import json
import time
import unittest

from core import melden as _melden
from core import statistik as _stat


class _FakeInfo:
    rc = 0


class _FakePub:
    def __init__(self):
        self.calls = []

    def publish(self, topic, payload, retain=False):
        self.calls.append((topic, payload, retain))
        return _FakeInfo()


def _event(now, camera="cam1", bestaetigt=None, ours=None, start=None):
    if bestaetigt is None:
        bestaetigt = []
    if ours is None:
        ours = {}
    return {
        "eid": "e1",
        "camera": camera,
        "ts": now,
        "start": start if start is not None else now,
        "kategorie": "erkannt" if bestaetigt else "unbekannt",
        "bestaetigt": list(bestaetigt),
        "ours": {k: dict(v) for k, v in (ours or {}).items()},
    }


class TestStatistikWindow(unittest.TestCase):
    def test_prune_by_time(self):
        s = _stat.Statistik()
        t0 = 1000.0
        s.add(_event(t0), now=t0)
        s.add(_event(t0 + 100), now=t0 + 100)
        snap = s.snapshot(t0 + 25 * 3600)
        self.assertEqual(snap["events"], 0)

    def test_window_keeps_recent(self):
        s = _stat.Statistik()
        t0 = 1000.0
        s.add(_event(t0), now=t0)
        snap = s.snapshot(t0 + 1 * 3600)
        self.assertEqual(snap["events"], 1)


class TestBuckets(unittest.TestCase):
    def _snap(self, mx):
        s = _stat.Statistik()
        s.add(_event(1000.0, bestaetigt=["p"], ours={"p": {"max": mx}}), now=1000.0)
        return s.snapshot(1000.0)

    def test_lt(self):
        self.assertEqual(self._snap(0.499)["conf_buckets"]["lt_0_5"], 1)

    def test_boundary_0_5(self):
        self.assertEqual(self._snap(0.5)["conf_buckets"]["0_5_to_0_7"], 1)

    def test_0_699(self):
        self.assertEqual(self._snap(0.699)["conf_buckets"]["0_5_to_0_7"], 1)

    def test_boundary_0_7(self):
        self.assertEqual(self._snap(0.7)["conf_buckets"]["ge_0_7"], 1)


class TestPersonCounts(unittest.TestCase):
    def test_person_once_per_event(self):
        s = _stat.Statistik()
        t0 = 1000.0
        s.add(_event(t0, bestaetigt=["Emily", "Ben"], ours={"Emily": {"max": 0.8}, "Ben": {"max": 0.6}}), now=t0)
        snap = s.snapshot(t0)
        self.assertEqual(snap["by_person"], {"Emily": 1, "Ben": 1})
        self.assertEqual(snap["events"], 1)

    def test_unknown(self):
        s = _stat.Statistik()
        t0 = 1000.0
        s.add(_event(t0, bestaetigt=[]), now=t0)
        snap = s.snapshot(t0)
        self.assertEqual(snap["unknown"], 1)
        self.assertEqual(snap["by_person"], {})

    def test_by_camera_and_hour(self):
        s = _stat.Statistik()
        t0 = 1000.0
        s.add(_event(t0, camera="front", bestaetigt=[]), now=t0)
        snap = s.snapshot(t0)
        self.assertEqual(snap["by_camera"], {"front": 1})
        self.assertEqual(sum(snap["by_hour"]), 1)


class TestEmpty(unittest.TestCase):
    def test_empty_payload_shape(self):
        s = _stat.Statistik()
        snap = s.snapshot(1000.0)
        self.assertEqual(snap["events"], 0)
        self.assertEqual(snap["by_hour"], [0] * 24)
        self.assertEqual(snap["by_person"], {})
        self.assertEqual(snap["unknown"], 0)
        self.assertEqual(snap["by_camera"], {})
        self.assertEqual(snap["conf_buckets"], {"lt_0_5": 0, "0_5_to_0_7": 0, "ge_0_7": 0})
        self.assertEqual(snap["version"], 1)
        self.assertEqual(snap["window_hours"], 24)
        self.assertIn("ts", snap)


class TestPayloadShape(unittest.TestCase):
    def test_keys_exact(self):
        s = _stat.Statistik()
        snap = s.snapshot(1000.0)
        self.assertEqual(set(snap.keys()), {"version", "ts", "window_hours", "events",
                                            "by_hour", "by_person", "unknown",
                                            "by_camera", "conf_buckets"})


class TestThrottle(unittest.TestCase):
    def test_by_time(self):
        s = _stat.Statistik(throttle_events=100)
        t0 = 1000.0
        s.add(_event(t0), now=t0)
        self.assertTrue(s.due(t0))
        s.add(_event(t0 + 30), now=t0 + 30)
        self.assertFalse(s.due(t0 + 30))
        s.add(_event(t0 + 60), now=t0 + 60)
        self.assertTrue(s.due(t0 + 60))

    def test_by_n_events(self):
        s = _stat.Statistik(throttle_seconds=10**9, throttle_events=3)
        t0 = 1000.0
        s.mark_published(t0)
        for i in range(2):
            s.add(_event(t0 + i), now=t0 + i)
        self.assertFalse(s.due(t0 + 2))
        s.add(_event(t0 + 3), now=t0 + 3)
        self.assertTrue(s.due(t0 + 3))


class TestRetainedFlag(unittest.TestCase):
    def test_publish_statistik_retained(self):
        pub = _FakePub()
        snap = {"version": 1, "events": 0}
        _melden.publish_statistik({}, pub, None, snap)
        self.assertEqual(len(pub.calls), 1)
        topic, payload, retain = pub.calls[0]
        self.assertEqual(topic, "verifyd/statistik")
        self.assertTrue(retain)
        self.assertEqual(json.loads(payload)["events"], 0)


class TestErkennungUnchanged(unittest.TestCase):
    def test_publish_erkennung_payload_keys(self):
        pub = _FakePub()
        entry = {
            "eid": "e1", "camera": "cam1", "ts": 1000.0, "start": 999.0,
            "kategorie": "erkannt", "bestaetigt": ["Emily"],
            "ours": {"Emily": {"max": 0.8, "win3s": 2}},
        }
        cfg = {}
        _melden.publish_erkennung(cfg, pub, None, lambda *a, **k: None, entry)
        self.assertEqual(len(pub.calls), 1)
        topic, payload, retain = pub.calls[0]
        self.assertEqual(topic, "verifyd/erkennung")
        d = json.loads(payload)
        for k in ("eid", "camera", "ts", "areas", "kategorie", "personen", "start"):
            self.assertIn(k, d)


if __name__ == "__main__":
    unittest.main()


class TestStringBestaetigt(unittest.TestCase):
    def test_string_name_not_split(self):
        s = _stat.Statistik()
        t0 = 1000.0
        ev = {"eid": "e1", "camera": "cam1", "ts": t0, "start": t0,
              "kategorie": "erkannt", "bestaetigt": "Emily", "ours": {}}
        s.add(ev, now=t0)
        snap = s.snapshot(t0)
        self.assertEqual(snap["by_person"], {"Emily": 1})
        self.assertEqual(snap["events"], 1)
        self.assertEqual(snap["unknown"], 0)


class TestThreadSafety(unittest.TestCase):
    def test_concurrent_adds_exact_totals(self):
        import threading
        s = _stat.Statistik()
        t0 = 1000.0
        N = 200
        def worker(i):
            s.add(_event(t0 + i, bestaetigt=["p"], camera="c"), now=t0 + i)
        ts = [threading.Thread(target=worker, args=(i,)) for i in range(N)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        snap = s.snapshot(t0 + 200)
        self.assertEqual(snap["events"], N)
        self.assertEqual(snap["by_person"].get("p"), N)
