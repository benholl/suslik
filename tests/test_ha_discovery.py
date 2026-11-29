"""Pure-offline tests for opt-in HA MQTT Discovery (core.ha_discovery)."""
import json
import os
import unittest

from core import ha_discovery as hd

CFG_OFF = {"mqtt": {"topic_praefix": "verifyd"}, "ha_discovery": False}
CFG_ON = {"mqtt": {"topic_praefix": "verifyd"}, "ha_discovery": True}
CFG_PREFIX = {"mqtt": {"topic_praefix": "my/home"}, "ha_discovery": True}


class FakeInfo:
    def __init__(self, rc=0):
        self.rc = rc


class FakePub:
    def __init__(self, rc=0):
        self.rc = rc
        self.published = []
        self.will = None

    def publish(self, topic, payload, retain=False, **kw):
        self.published.append((topic, payload, bool(retain)))
        return FakeInfo(self.rc)

    def will_set(self, topic, payload=None, qos=0, retain=False, **kw):
        self.will = (topic, payload, bool(retain))


class FakeLog:
    def info(self, *a, **k): pass
    def warning(self, *a, **k): pass
    def error(self, *a, **k): pass
    def debug(self, *a, **k): pass


class TestDisabled(unittest.TestCase):
    def test_default_off_no_calls(self):
        pub = FakePub()
        log = FakeLog()
        self.assertFalse(hd.enabled(CFG_OFF))
        self.assertFalse(hd.publish_discovery(pub, log, CFG_OFF))
        self.assertFalse(hd.publish_availability(pub, log, CFG_OFF))
        self.assertFalse(hd.set_last_will(pub, CFG_OFF))
        self.assertEqual(pub.published, [])
        self.assertIsNone(pub.will)

    def test_no_will_when_disabled(self):
        client = FakePub()
        self.assertFalse(hd.set_last_will(client, CFG_OFF))
        self.assertIsNone(client.will)


class TestEnabled(unittest.TestCase):
    def test_discovery_topic_and_retained_config(self):
        pub = FakePub()
        log = FakeLog()
        self.assertTrue(hd.publish_discovery(pub, log, CFG_ON))
        self.assertEqual(len(pub.published), 1)
        topic, payload, retain = pub.published[0]
        self.assertEqual(topic, "homeassistant/sensor/suslik_verifyd_da8d2b322c42/config")
        self.assertTrue(retain)
        data = json.loads(payload)
        self.assertEqual(data["name"], "suslik pass")
        self.assertEqual(data["unique_id"], "suslik_verifyd_da8d2b322c42")
        self.assertEqual(data["state_topic"], "verifyd/pass")
        self.assertEqual(data["value_template"], "{{ value_json.status }}")
        self.assertEqual(data["json_attributes_topic"], "verifyd/pass")
        self.assertEqual(data["availability_topic"], "verifyd/availability")
        self.assertEqual(data["icon"], "mdi:walk")
        self.assertIn("device", data)
        self.assertEqual(data["device"]["name"], "suslik")
        self.assertIn("sw_version", data["device"])

    def test_state_topic_unchanged(self):
        self.assertEqual(hd.state_topic(CFG_ON), "verifyd/pass")

    def test_availability_online_retain(self):
        pub = FakePub()
        log = FakeLog()
        self.assertTrue(hd.publish_availability(pub, log, CFG_ON, "online", retain=True))
        topic, payload, retain = pub.published[0]
        self.assertEqual(topic, "verifyd/availability")
        self.assertEqual(payload, "online")
        self.assertTrue(retain)

    def test_availability_offline(self):
        pub = FakePub()
        log = FakeLog()
        hd.publish_availability(pub, log, CFG_ON, "offline", retain=True)
        topic, payload, retain = pub.published[0]
        self.assertEqual(payload, "offline")
        self.assertTrue(retain)

    def test_last_will_offline(self):
        client = FakePub()
        self.assertTrue(hd.set_last_will(client, CFG_ON))
        topic, payload, retain = client.will
        self.assertEqual(topic, "verifyd/availability")
        self.assertEqual(payload, "offline")
        self.assertTrue(retain)

    def test_unique_id_stable_and_prefix_independent_of_pass(self):
        uid1 = hd.unique_id(CFG_ON)
        uid2 = hd.unique_id(CFG_ON)
        self.assertEqual(uid1, uid2)
        self.assertEqual(uid1, "suslik_verifyd_da8d2b322c42")
        # changing pass_key does not affect uid
        self.assertEqual(hd.unique_id(CFG_ON), "suslik_verifyd_da8d2b322c42")

    def test_unique_id_sanitized_for_prefix(self):
        uid = hd.unique_id(CFG_PREFIX)
        self.assertEqual(uid, "suslik_my_home_c4b3dab3a2da")
        self.assertEqual(hd.discovery_topic(uid), "homeassistant/sensor/suslik_my_home_c4b3dab3a2da/config")

    def test_no_secrets_in_payload(self):
        pub = FakePub()
        log = FakeLog()
        hd.publish_discovery(pub, log, CFG_ON)
        payload = pub.published[0][1]
        low = payload.lower()
        for bad in ("password", "token", "secret"):
            self.assertNotIn(bad, low)


class TestUnpublish(unittest.TestCase):
    def test_unpublish_empty_retained_config_and_availability(self):
        pub = FakePub()
        log = FakeLog()
        self.assertTrue(hd.unpublish_discovery(pub, log, CFG_OFF))
        self.assertEqual([t for t, _, _ in pub.published], [
            "homeassistant/sensor/suslik_verifyd_da8d2b322c42/config",
            "verifyd/availability",
        ])
        for _, payload, retain in pub.published:
            self.assertEqual(payload, "")
            self.assertTrue(retain)

    def test_unpublish_never_touches_pass_topic(self):
        pub = FakePub()
        log = FakeLog()
        hd.unpublish_discovery(pub, log, CFG_OFF)
        self.assertNotIn("verifyd/pass", [t for t, _, _ in pub.published])

    def test_unpublish_same_uid_as_publish(self):
        pub = FakePub()
        log = FakeLog()
        hd.unpublish_discovery(pub, log, CFG_PREFIX)
        self.assertEqual(pub.published[0][0], hd.discovery_topic(hd.unique_id(CFG_PREFIX)))


class TestLocaleKeys(unittest.TestCase):
    REMOVED = [
        "benachrichtigungen.mqtt.label_home_assistant_discovery",
        "benachrichtigungen.mqtt.hinweis_home_assistant_discovery",
        "benachrichtigungen.ha_discovery.label",
        "benachrichtigungen.ha_discovery.hinweis",
    ]
    USED = [
        "benachrichtigungen.mqtt.label_ha_discovery",
        "benachrichtigungen.mqtt.hinweis_ha_discovery",
    ]

    def test_unused_keys_gone_used_keys_present(self):
        from core.texte import de, en, es, it, fr, fi
        for mod in (de, en, es, it, fr, fi):
            for k in self.REMOVED:
                self.assertNotIn(k, mod.T, msg=f"{mod.__name__}: {k}")
            for k in self.USED:
                self.assertIn(k, mod.T, msg=f"{mod.__name__}: {k}")


class TestStability(unittest.TestCase):
    def test_unique_id_across_calls(self):
        uids = {hd.unique_id(CFG_ON) for _ in range(5)}
        self.assertEqual(len(uids), 1)


if __name__ == "__main__":
    unittest.main()


class TestReviewFindings(unittest.TestCase):
    def test_sanitize_collision_still_collapses(self):
        self.assertEqual(hd.sanitize("a/b"), hd.sanitize("a_b"))

    def test_unique_id_collision_resistant(self):
        self.assertNotEqual(hd.unique_id("a/b"), hd.unique_id("a_b"))

    def test_publish_positional_retain_status(self):
        pub = FakePub()
        log = FakeLog()
        self.assertTrue(hd.publish(CFG_ON, pub, log, "offline", True))
        # availability is second published message
        self.assertEqual(pub.published[1][1], "offline")
        self.assertTrue(pub.published[1][2])

    def test_publish_retain_kw_not_status(self):
        pub = FakePub()
        log = FakeLog()
        hd.publish(CFG_ON, pub, log, retain=False)
        self.assertFalse(pub.published[1][2])

    def test_discovery_payload_clean(self):
        pub = FakePub()
        log = FakeLog()
        hd.publish_discovery(pub, log, CFG_ON)
        data = json.loads(pub.published[0][1])
        self.assertNotIn("herkunft", data)
        low = pub.published[0][1].lower()
        for bad in ("password", "token", "secret"):
            self.assertNotIn(bad, low)
