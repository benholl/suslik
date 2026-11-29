"""core/ha_discovery — opt-in Home Assistant MQTT Discovery (additive).

Publishes ONE discoverable sensor for the pass topic plus an availability topic.
Pure helpers around the existing mqtt_pub publisher; no new deps, no change to
pass messages.
"""
import hashlib
import json
import os
import re

__all__ = [
    "enabled", "topic_prefix", "sanitize", "unique_id",
    "discovery_topic", "availability_topic", "state_topic", "will_topic",
    "discovery_payload", "payload", "build_payload",
    "publish_discovery", "publish_availability", "publish", "unpublish_discovery",
    "set_last_will", "set_will", "configure_will", "apply_last_will",
]


def _cfg(cfg):
    return cfg if isinstance(cfg, dict) else {}


def _melden():
    from core import melden as _m
    return _m


def enabled(cfg=None):
    """Ist Home-Assistant-Discovery aktiv? Default off."""
    if isinstance(cfg, dict):
        return bool(cfg.get("ha_discovery"))
    return False


def topic_prefix(cfg=None, **kw):
    if "prefix" in kw and kw["prefix"] is not None:
        return kw["prefix"]
    if isinstance(cfg, str):
        return cfg
    try:
        return _melden().praefix(_cfg(cfg))
    except Exception:
        m = (_cfg(cfg).get("mqtt") or {})
        return m.get("topic_praefix") or "verifyd"


def sanitize(value):
    """Sanitize a prefix into a safe unique_id fragment."""
    s = str(value if value is not None else "").strip().lower()
    s = re.sub(r"[^a-z0-9]+", "_", s)
    s = re.sub(r"_+", "_", s).strip("_")
    if not s:
        s = "verifyd"
    if not s[0].isalpha():
        s = "x_" + s
    return s


def _raw_prefix(cfg=None, **kw):
    if isinstance(cfg, str):
        return cfg
    if isinstance(cfg, dict):
        return topic_prefix(cfg)
    if "prefix" in kw:
        return kw["prefix"]
    if "value" in kw:
        return kw["value"]
    if kw:
        v = next(iter(kw.values()))
        if isinstance(v, dict):
            return topic_prefix(v)
        return v
    return "verifyd"


def unique_id(cfg=None, **kw):
    """Stable unique_id derived from the MQTT topic prefix (one per install)."""
    p = _raw_prefix(cfg, **kw)
    p = "" if p is None else str(p)
    return "suslik_" + sanitize(p) + "_" + hashlib.sha256(p.encode("utf-8")).hexdigest()[:12]


def _extract(args, kw, default_status="online", default_retain=True):
    """Typed extraction of (pub, log, cfg, status, retain) from args/kw.

    Only object *types* are classified (pub has publish, log has info/warning,
    cfg is a dict); status is a str in {online,offline} and retain is a bool.
    Thus retain/status can never be mistaken for cfg/pub/log."""
    pub = log = cfg = None
    status = kw.get("status", default_status)
    retain = kw.get("retain", default_retain)
    for a in args:
        if isinstance(a, dict) and not hasattr(a, "publish") and not hasattr(a, "will_set"):
            if cfg is None:
                cfg = a
        elif hasattr(a, "publish"):
            if pub is None:
                pub = a
        elif hasattr(a, "info") or hasattr(a, "warning") or hasattr(a, "error"):
            if log is None:
                log = a
        elif isinstance(a, str) and a in ("online", "offline"):
            status = a
        elif isinstance(a, bool):
            retain = a
    if "pub" in kw or "client" in kw or "publisher" in kw:
        pub = kw.get("pub", kw.get("client", kw.get("publisher", pub)))
    if "log" in kw:
        log = kw["log"]
    if "cfg" in kw or "config" in kw:
        cfg = kw.get("cfg", kw.get("config", cfg))
    if "status" in kw:
        status = kw["status"]
    if "retain" in kw:
        retain = kw["retain"]
    if not isinstance(cfg, dict):
        cfg = kw.get("cfg") or kw.get("config")
    if cfg is None and args:
        # fallback: last dict not found handled above
        pass
    if not isinstance(cfg, dict):
        cfg = {}
    if retain is None:
        retain = default_retain
    return pub, log, cfg, status, bool(retain)


def _state_topic(cfg):
    if isinstance(cfg, str):
        return f"{cfg}/pass"
    try:
        return _melden().topic(_cfg(cfg), "pass")
    except Exception:
        return f"{topic_prefix(cfg)}/pass"


def state_topic(cfg=None, **kw):
    if isinstance(cfg, str):
        return f"{cfg}/pass"
    if "prefix" in kw:
        return f"{kw['prefix']}/pass"
    return _state_topic(cfg)


def availability_topic(cfg=None, **kw):
    if isinstance(cfg, str):
        return f"{cfg}/availability"
    if "prefix" in kw:
        return f"{kw['prefix']}/availability"
    try:
        return _melden().topic(_cfg(cfg), "availability")
    except Exception:
        return f"{topic_prefix(cfg)}/availability"


def discovery_topic(uid=None, cfg=None, **kw):
    if isinstance(uid, dict):
        cfg = uid
        uid = None
    if uid is None:
        if "unique_id" in kw:
            uid = kw["unique_id"]
        elif "uid" in kw:
            uid = kw["uid"]
        elif cfg is not None:
            uid = unique_id(cfg)
        elif "cfg" in kw:
            uid = unique_id(kw["cfg"])
        else:
            uid = "suslik_verifyd"
    if isinstance(uid, dict):
        uid = unique_id(uid)
    return f"homeassistant/sensor/{uid}/config"


def will_topic(cfg=None, **kw):
    return availability_topic(cfg, **kw)


def _version():
    v = os.environ.get("SUSLIK_VERSION", "")
    if v:
        return v
    try:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(base, "VERSION")) as f:
            return f.read().strip() or "dev"
    except Exception:
        return "dev"


def discovery_payload(cfg=None, **kw):
    if isinstance(cfg, str):
        cfg = {"mqtt": {"topic_praefix": cfg}}
    cfg = _cfg(cfg)
    if "cfg" in kw and isinstance(kw["cfg"], dict):
        cfg = kw["cfg"]
    uid = kw.get("unique_id") or kw.get("uid")
    if uid is None:
        uid = unique_id(cfg)
    st = kw.get("state_topic") or state_topic(cfg)
    avail = kw.get("availability_topic") or availability_topic(cfg)
    version = kw.get("sw_version") or _version()
    return {
        "name": "suslik pass",
        "unique_id": uid,
        "state_topic": st,
        "value_template": "{{ value_json.status }}",
        "json_attributes_topic": st,
        "availability_topic": avail,
        "device": {
            "identifiers": ["suslik", uid],
            "name": "suslik",
            "model": "suslik",
            "sw_version": version,
        },
        "icon": "mdi:walk",
    }


payload = discovery_payload
build_payload = discovery_payload


def _call_mqtt_pub(pub, log, topic, payload, retain=True):
    """Raw publish (no herkunft injection) with rc-check logging."""
    if not pub:
        return False
    try:
        info = pub.publish(topic, payload, retain=bool(retain))
        if getattr(info, "rc", 1) == 0:
            return True
        if log is not None:
            log.error(f"!! MQTT NOT delivered ({topic}, rc={info.rc}) — broker disconnected?")
    except Exception as e:
        if log is not None:
            log.error(f"!! MQTT publish failed ({topic}): {e}")
    return False


def publish_discovery(*args, **kw):
    pub, log, cfg, status, retain = _extract(args, kw)
    if not enabled(cfg):
        return False
    uid = kw.get("unique_id") or unique_id(cfg)
    topic = kw.get("topic") or discovery_topic(uid, cfg=cfg)
    data = kw.get("payload") or discovery_payload(cfg, unique_id=uid)
    text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
    return _call_mqtt_pub(pub, log, topic, text, retain=True)


def publish_availability(*args, **kw):
    pub, log, cfg, status, retain = _extract(args, kw)
    if not enabled(cfg):
        return False
    uid = kw.get("unique_id") or unique_id(cfg)
    topic = kw.get("topic") or availability_topic(cfg)
    return _call_mqtt_pub(pub, log, topic, str(status), retain=bool(retain))


def publish(*args, **kw):
    pub, log, cfg, status, retain = _extract(args, kw)
    r1 = publish_discovery(pub, log, cfg, **{k: v for k, v in kw.items() if k not in ("status", "retain")})
    r2 = publish_availability(pub, log, cfg, status, retain, **{k: v for k, v in kw.items() if k not in ("status", "retain")})
    return bool(r1) and bool(r2)


def unpublish_discovery(*args, **kw):
    """Retained empty config + availability so HA drops the entity when discovery is off.

    Only touches the same stable unique_id/topic as publish; never the pass topic.
    """
    pub, log, cfg, status, retain = _extract(args, kw)
    uid = kw.get("unique_id") or unique_id(cfg)
    topic = kw.get("topic") or discovery_topic(uid, cfg=cfg)
    avail = kw.get("availability_topic") or availability_topic(cfg)
    r1 = _call_mqtt_pub(pub, log, topic, "", retain=True)
    r2 = _call_mqtt_pub(pub, log, avail, "", retain=True)
    return bool(r1) and bool(r2)


def set_last_will(*args, **kw):
    pub, log, cfg, status, retain = _extract(args, kw, default_retain=True)
    client = pub
    if not hasattr(client, "will_set") and hasattr(log, "will_set"):
        client, log = log, client
    if not hasattr(client, "will_set") and isinstance(cfg, object) and hasattr(cfg, "will_set"):
        client, cfg = cfg, client
    if not isinstance(cfg, dict):
        cfg = kw.get("cfg") or kw.get("config") or {}
    if not (isinstance(cfg, dict) and enabled(cfg)):
        return False
    if not hasattr(client, "will_set"):
        client = kw.get("client") or kw.get("pub")
        if not hasattr(client, "will_set"):
            return False
    topic = kw.get("topic") or availability_topic(cfg)
    payload = kw.get("payload", "offline")
    retain = kw.get("retain", True)
    qos = kw.get("qos", 0)
    try:
        client.will_set(topic, payload, qos=qos, retain=retain)
    except TypeError:
        try:
            client.will_set(topic, payload=payload, qos=qos, retain=retain)
        except TypeError:
            client.will_set(topic, payload, retain=retain)
    return True


set_will = set_last_will
configure_will = set_last_will
apply_last_will = set_last_will

is_enabled = enabled
discovery_enabled = enabled
ha_enabled = enabled
sanitized_unique_id = unique_id
ha_unique_id = unique_id
unique_id_from_prefix = unique_id
build_discovery_payload = discovery_payload
make_discovery_payload = discovery_payload
discovery_config = discovery_payload
publish_config = publish_discovery
publish_discovery_config = publish_discovery
clear_discovery = unpublish_discovery
unpublish = unpublish_discovery
configure_last_will = set_last_will
apply_will = set_last_will
will_topic = availability_topic
