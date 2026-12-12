# Suslik stats publisher - implementation brief

Date: 2026-12-08. Owner: separate session in this repo (parallel to the ha-config digest work).

## Goal
Publish aggregate recognition statistics over MQTT so Home Assistant can feed
camera charts (hourly histogram, identity/category mix) without parsing prose.

## Step 0 - reconcile checkout with deployed image (DO THIS FIRST)
- Checkout: branch `feature/ui-copy-wording`, `VERSION` = 0.1.1.115.
- Deployed container reported as `suslik:0.1.1.117-combined-gpu`; the pass
  publisher lives on `feature/pass-mqtt-frames` (not this branch).
- `git fetch --all --prune`, inspect the image digest/labels, and diff the
  deployed `verifyd.py` / `core/melden.py` against the checkout.
- If the deployed commit is absent from this repo, STOP and ask. Never patch
  from the stale checkout assuming it matches the container.
- Branch: `git switch -c opencode/suslik-stats-publisher <deployed-lineage>`.

## Step 1 - understand the existing publish path
- `core/melden.py:496` heartbeat; `:113-117` MQTT topic prefix (`verifyd`);
  `:520` `publish_erkennung` (verdict: eid, camera, areas, kategorie,
  personen[{name,cos,win,stufe}], start, ts).
- `verifyd.py:9292` and `:25873` call sites; `:27201` `szene_unbekannt`;
  `:12765` `mqtt_publish` flag; `:12927` `koerper_meldet_ha`.
- Read `docs/configuration.md` and `docs/architecture.md` before editing.

## Step 2 - payload contract (v1)
Topic: `<prefix>/statistik` (default `verifyd/statistik`), retained, same QoS
as `verifyd/erkennung`. No images, paths or PII beyond identity names.

```json
{
  "version": 1,
  "ts": "ISO8601",
  "window_hours": 24,
  "events": 57,
  "by_hour": [0, 0, 1, 0],
  "by_person": {"Emily": 4, "Ben": 2},
  "unknown": 9,
  "by_camera": {"front_door": 31},
  "conf_buckets": {"lt_0_5": 3, "0_5_to_0_7": 5, "ge_0_7": 12}
}
```
Rules: rolling in-memory window; prune by timestamp; throttle publishes to
>=60 s or every N events; retained so HA recovers state after restart.

## Step 3 - implementation
- New `core/statistik.py`: pure aggregation class `add(verdict)`,
  `snapshot(now)`, prune; no MQTT dependency so it is unit-testable.
- `core/melden.py`: `publish_statistik(...)` beside `publish_erkennung`.
- `verifyd.py`: feed `add()` at the erkennung call sites; publish the
  snapshot on the throttle; gate with config `mqtt.statistik` (default false).
- Update `verifyd.yaml.example` and `docs/configuration.md`.

## Step 4 - verification
- Unit tests: window pruning, confidence bucket boundaries, person counts,
  empty input, payload shape.
- Broker smoke: enable toggle, `mosquitto_sub -t verifyd/statistik -C 1`,
  validate JSON.
- Regression: existing `verifyd/erkennung` payload unchanged for a sample event;
  toggle off means zero new publishes.

## Step 5 - HA consumer contract (separate ha-config PR)
- MQTT sensor `sensor.suslik_statistik` on `verifyd/statistik` with JSON
  attributes; feed hourly histogram and identity/category mix charts.
- HA must tolerate missing keys (new topic absent, retained payload older).

## Step 6 - deploy gate (explicit approval required)
- Build combined-gpu image, tag, update compose, restart.
- Verify `/health`, MQTT payload, HA sensor.
- Document rollback to the previous image tag.

## Acceptance
- [ ] Step 0 reconciliation completed (deployed lineage identified)
- [ ] payload validated by unit test
- [ ] toggle off = no new publishes
- [ ] toggle on = retained JSON within 60 s of an event
- [ ] existing topics unchanged
- [ ] docs updated
