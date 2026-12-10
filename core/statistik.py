"""core/statistik — rollende Erkennungs-Statistik fuer den MQTT-Publisher.

Reine Aggregations-Klasse, KEIN MQTT-Import: deshalb unit-testbar. Der Dienst
fuettert sie bei jedem `publish_erkennung` mit dem Urteil (Entry) und fragt
den Throttle, ob jetzt publiziert wird; `publish_statistik` in core/melden.py
uebernimmt den Versand.

Semantik (v1-Payload):
- `by_hour`: Histogramm der Stunde-des-Tages (LOKAL) der Ereignisse im Fenster,
  24 Zahlen, Index = Stunde 0..23.
- `by_person`: bestaetigte Namen, EINMAL pro Ereignis (keine Doppelzaehlung,
  wenn eine Person in mehreren Frames bestaetigt wurde — das Urteil traegt
  `bestaetigt` schon als eindeutige Liste).
- `unknown`: Ereignisse ohne bestaetigten Namen (leeres `bestaetigt`).
- `by_camera`: Anzahl der Ereignisse je Kamera.
- `conf_buckets`: max. Kosinus der bestaetigten Personen pro Ereignis;
  <0.5 -> `lt_0_5`, 0.5..0.7 -> `0_5_to_0_7`, >=0.7 -> `ge_0_7`.
  Ereignisse ohne verwertbaren Wert werden uebersprungen (kein Bucket).

Fenster: rollend 24 h im Speicher, Pruning nach Ereignis-Zeitstempel (beim
add() und beim snapshot()).

Throttle: publizieren, wenn seit dem letzten Publish >= 60 s vergangen sind
ODER seitdem N (Default 10) Ereignisse eingegangen sind. Der erste Publish
ist sofort faellig (kein vorheriger Zeitpunkt).

Keine Bilder, Pfade oder PII ueber Identitaets-Namen hinaus.
"""
import threading
import time
from datetime import datetime, timezone


WINDOW_HOURS_DEFAULT = 24
THROTTLE_SECONDS_DEFAULT = 60
THROTTLE_EVENTS_DEFAULT = 10


def _epoch(wert):
    """Zeitangabe (epoch float/int, datetime oder ISO-String) -> epoch float,
    sonst None."""
    if wert is None:
        return None
    if isinstance(wert, bool):
        return None
    if isinstance(wert, (int, float)):
        # Millisekunden abfangen (13-stellig) -> Sekunden
        v = float(wert)
        if v > 1e12:
            v /= 1000.0
        return v
    if isinstance(wert, datetime):
        dt = wert
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.now().astimezone().tzinfo)
        return dt.timestamp()
    if isinstance(wert, str):
        s = wert.strip()
        if not s:
            return None
        try:
            # ISO 8601, 'Z' erlauben
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=datetime.now().astimezone().tzinfo)
            return dt.timestamp()
        except ValueError:
            try:
                return float(s)
            except ValueError:
                return None
    return None


def _extract_ts(urteil, fallback):
    if not isinstance(urteil, dict):
        try:
            return float(fallback)
        except (TypeError, ValueError):
            return time.time()
    for key in ("start", "ts", "event_ts", "zeit", "timestamp", "start_ts"):
        v = urteil.get(key)
        e = _epoch(v)
        if e is not None:
            return e
    try:
        return float(fallback)
    except (TypeError, ValueError):
        return time.time()


class Statistik:
    def __init__(self, window_hours=WINDOW_HOURS_DEFAULT,
                 throttle_seconds=THROTTLE_SECONDS_DEFAULT,
                 throttle_events=THROTTLE_EVENTS_DEFAULT,
                 now=None):
        self.window_hours = int(window_hours)
        self.throttle_seconds = float(throttle_seconds)
        self.throttle_events = int(throttle_events)
        self._events = []
        self._last_publish = None
        self._since = 0
        self._lock = threading.RLock()
        if now is not None:
            # Test-Hilfe: Zeitpunkt des letzten Publishes vorseeden
            ep = _epoch(now)
            if ep is not None:
                self._last_publish = ep

    # --- Schreiben / Pruning ---
    def add(self, urteil, now=None):
        fallback = now if now is not None else time.time()
        ep = _extract_ts(urteil, fallback)
        u = urteil if isinstance(urteil, dict) else {}
        best = u.get("bestaetigt")
        if best is None:
            best = []
        if isinstance(best, str):
            best = [best]
        try:
            best = list(best)
        except TypeError:
            best = []
        ours = u.get("ours")
        if not isinstance(ours, dict):
            ours = {}
        rec = {
            "ts": float(ep),
            "camera": u.get("camera"),
            "bestaetigt": best,
            "ours": ours,
            "kategorie": u.get("kategorie"),
        }
        with self._lock:
            self._events.append(rec)
            self.prune(ep)
            if any(e is rec for e in self._events):
                self._since += 1
        return rec

    def prune(self, now=None):
        with self._lock:
            if now is None:
                now = time.time()
            ep = _epoch(now)
            if ep is None:
                ep = float(now)
            cutoff = float(ep) - self.window_hours * 3600.0
            self._events = [e for e in self._events if float(e["ts"]) >= cutoff]

    # --- Snapshot ---
    def _snapshot_impl(self, now=None):
        if now is None:
            now = time.time()
        ep = _epoch(now)
        if ep is None:
            ep = float(now)
        self.prune(ep)
        by_hour = [0] * 24
        by_person = {}
        unknown = 0
        by_camera = {}
        buckets = {"lt_0_5": 0, "0_5_to_0_7": 0, "ge_0_7": 0}
        for e in self._events:
            try:
                dt = datetime.fromtimestamp(float(e["ts"]))
            except (ValueError, OSError, OverflowError):
                dt = datetime.now()
            if 0 <= dt.hour < 24:
                by_hour[dt.hour] += 1
            best = e.get("bestaetigt") or []
            if isinstance(best, str):
                best = [best]
            if not best:
                unknown += 1
            else:
                for name in best:
                    by_person[name] = by_person.get(name, 0) + 1
                ours = e.get("ours") or {}
                vals = []
                for p in best:
                    v = (ours.get(p) or {}).get("max")
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        vals.append(float(v))
                if vals:
                    mx = max(vals)
                    if mx < 0.5:
                        buckets["lt_0_5"] += 1
                    elif mx < 0.7:
                        buckets["0_5_to_0_7"] += 1
                    else:
                        buckets["ge_0_7"] += 1
            cam = e.get("camera")
            if cam is not None:
                by_camera[cam] = by_camera.get(cam, 0) + 1
        try:
            ts_iso = datetime.fromtimestamp(float(ep)).isoformat()
        except (ValueError, OSError, OverflowError):
            ts_iso = datetime.now().isoformat()
        return {
            "version": 1,
            "ts": ts_iso,
            "window_hours": self.window_hours,
            "events": len(self._events),
            "by_hour": by_hour,
            "by_person": by_person,
            "unknown": unknown,
            "by_camera": by_camera,
            "conf_buckets": buckets,
        }

    def snapshot(self, now=None):
        with self._lock:
            return self._snapshot_impl(now)

    # --- Throttle ---
    def due(self, now=None):
        with self._lock:
            if now is None:
                now = time.time()
            ep = _epoch(now)
            if ep is None:
                ep = float(now)
            if self._last_publish is None:
                faellig = True
            else:
                faellig = ((ep - self._last_publish) >= self.throttle_seconds
                           or self._since >= self.throttle_events)
            if faellig:
                self._last_publish = float(ep)
                self._since = 0
            return bool(faellig)

    # Aliasse / Test-Hilfen
    def faellig(self, now=None):
        return self.due(now)

    def should_publish(self, now=None):
        return self.due(now)

    def publish_due(self, now=None):
        return self.due(now)

    def is_due(self, now=None):
        return self.due(now)

    def throttle(self, now=None):
        return self.due(now)

    def throttle_due(self, now=None):
        return self.due(now)

    def mark_published(self, now=None):
        with self._lock:
            if now is None:
                now = time.time()
            ep = _epoch(now)
            if ep is None:
                ep = float(now)
            self._last_publish = float(ep)
            self._since = 0


# Aliasse fuer Klassen-Namen (Tests/Importe)
Stats = Statistik
StatistikAggregator = Statistik
Aggregator = Statistik
StatsAggregator = Statistik
RecognitionStats = Statistik
StatistikPublisher = Statistik


# Modul-Level Convenience: ein frischer Aggregator (Tests koennen `statistik.Statistik()` nutzen)
def create(window_hours=WINDOW_HOURS_DEFAULT, throttle_seconds=THROTTLE_SECONDS_DEFAULT,
          throttle_events=THROTTLE_EVENTS_DEFAULT):
    return Statistik(window_hours=window_hours, throttle_seconds=throttle_seconds,
                     throttle_events=throttle_events)
