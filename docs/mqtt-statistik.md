# Suslik MQTT statistics (mqtt.statistik)

Opt-in aggregate recognition statistics over MQTT for Home Assistant charts.
Off by default (`mqtt.statistik: false`). Topic: `<prefix>/statistik`
(default `verifyd/statistik`), retained, same QoS as `verifyd/erkennung`.

## Payload contract (v1)

```json
{
  "version": 1,
  "ts": "2026-12-09T06:43:36.510000",
  "window_hours": 24,
  "events": 57,
  "by_hour": [0, 0, 1, 0],
  "by_person": {"Emily": 4, "Ben": 2},
  "unknown": 9,
  "by_camera": {"front_door": 31},
  "conf_buckets": {"lt_0_5": 3, "0_5_to_0_7": 5, "ge_0_7": 12}
}
```

Fields:
- `version` — payload version (1).
- `ts` — ISO8601 publish time (local).
- `window_hours` — rolling window (24).
- `events` — number of events in the window.
- `by_hour` — 24 integers, hour-of-day (local) histogram of events.
- `by_person` — confirmed identity names -> count (once per event).
- `unknown` — events without a confirmed name.
- `by_camera` — camera -> event count.
- `conf_buckets` — max cosine of confirmed persons per event:
  `lt_0_5` (<0.5), `0_5_to_0_7` (0.5..0.7), `ge_0_7` (>=0.7).
  Events without a usable value are skipped.

No images, paths or PII beyond identity names. Rolling in-memory 24 h window,
pruned by event timestamp. Publishes throttled to at most once per 60 s or
every 10 events. Consumers must tolerate missing keys (older retained payloads,
absent topic).

## HA consumer example (tolerant)

```yaml
mqtt:
  sensor:
    - name: "Suslik statistik"
      state_topic: "verifyd/statistik"
      value_template: "{{ value_json.events }}"
      json_attributes_topic: "verifyd/statistik"
```

Use `value_json.by_hour[3]` etc. in template sensors; guard with
`value_json.by_hour is defined`.
```