import os
import tempfile
import threading
import unittest

from core import livewache as _lw


class TestSentinelDelivery(unittest.TestCase):
    def test_sentinel_delivered_when_queue_full(self):
        d = tempfile.mkdtemp()
        cfg = {"data_dir": d}
        eng = _lw.Engine(cfg)
        # Queue completely fill
        for i in range(256):
            eng._mqtt_q.put_nowait({"x": i})
        received = []

        def consumer():
            while True:
                item = eng._mqtt_q.get()
                if item is None:
                    received.append(None)
                    break

        t = threading.Thread(target=consumer, daemon=True)
        eng._mqtt_thread = t
        t.start()
        eng.stop()
        t.join(timeout=10)
        self.assertEqual(received, [None])


if __name__ == "__main__":
    unittest.main()


class TestMinimalDiscard(unittest.TestCase):
    def test_exactly_one_oldest_dropped(self):
        import queue
        d = tempfile.mkdtemp()
        cfg = {"data_dir": d}
        eng = _lw.Engine(cfg)
        for i in range(256):
            eng._mqtt_q.put_nowait({"x": i})
        t = threading.Thread(target=lambda: None)
        t.start()
        eng._mqtt_thread = t
        eng.stop()
        t.join(timeout=10)
        items = []
        while True:
            try:
                items.append(eng._mqtt_q.get_nowait())
            except queue.Empty:
                break
        self.assertEqual(len(items), 256)
        self.assertEqual(items[0], {"x": 1})
        self.assertIsNone(items[-1])
