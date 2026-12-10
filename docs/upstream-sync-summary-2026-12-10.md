---
title: Upstream sync summary 2026-12-10
tags: [suslik, upstream-sync, deploy, hardening]
sourceRefs: [docs/code-review-2026-12-08.md, docs/mqtt-statistik.md, docs/suslik-stats-publisher-plan.md]
lastReviewed: 2026-12-10
---

# Suslik upstream sync — summary (2026-12-10)

Personal fork (`benholl/suslik`) at `opencode/upstream-sync-2026-12-08`,
HEAD `972f2fc`. No upstream PRs; fork-only push policy.

## Goal and base

- Fork base `0.1.1.115` (deployed `0.1.1.117` combined image) merged with
  upstream `v0.1.1.120` at merge base `42e2c4a` (26 commits on top).
- Conflict playbook: `VERSION` = upstream (`0.1.1.120`), `CHANGELOG` keeps
  `Unreleased` section, locale files value-union (no key drops).
- Thin-overlay deploy recipe used (no full rebuild); image `suslik:0.1.1.120-sync-972f2fc-gpu`.

## Security (S1–S8)

Fixed in `8c8cc70`, follow-up `f2391c0`, S3 audit `1748041`:
- S1: optional `web_token` gate before `make_handler` (empty token = no auth, unchanged behaviour; `/health` always exempt).
- S2/S7: Content-Length clamp (400/411/413, duplicate/negative rejected) in `_body_bytes`.
- S3: `refquelle.body_image` contained via `realpath` (path traversal closed).
- S4: `/review`, `/fremde` file paths anchored with `realpath` vs data dir.
- S5: `/vision/galerie/bild/` uses `realpath` (not `normpath`) for base+target.
- S6: Dockerfile note — container still runs as root (documented, not changed).
- S8: resource-limit guidance added to docker yamls (comments only; `worker` default stays on — see M1).

## Memory / lifecycle (M1–M17)

- M1: worker kept ON (it IS consumed by E3); not disabled, documented.
- M2: `atexit.register(svc.worker_stoppen)` in `main()`.
- M3: daemon=True compute threads; cancellation NOT wired (deferred).
- M4: bounded `schlange`/`bg_schlange` queues.
- M5: bounded `_mqtt_q` with drop counter.
- M6: melde threads reused/pruned on registration.
- M7: dead-thread filter + shorter per-thread join budget.
- M8: `start_*` sequence wrapped in try/except + log.
- M9: short boot ping deadline for worker.

Follow-ups (M10–M17):
- M10: shutdown drain with deadline + force-exit, stranded job ids logged.
- M11: ORT sessions process-lifetime ownership documented; eviction no longer claims release.
- M12: `prewarm_views` config-gated.
- M13: durable worker boot flag surfaced in `/health`.
- M14: `analyse_timeout_s` setdefault in `load_config`.
- M15: intra-op threads capped to 4 on auto path.
- M16: `finally`-close job-local resources before `_abmelden`.
- M17: skip self-watch/live supervisor when no live guard enabled.

## Learning / CLI (L1–L15)

- L1: cluster matrix capped (n×n float64 SUM bounded) — highlighted.
- L2: `cmd_import` streamed/sized (no unbounded `r.read()`).
- L3: `gruppen_sichtung` keeps embeddings cached, rare cv2 fallback.
- L4: `_norm_nachmessen` reuses cached norm behind `_norm_lohnt`.
- L5: ONNX sessions released on CLI exit.
- L6: single-pass `scandir` instead of two `listdir` walks.
- L7: `bild_metriken` cached by `ref_id`.
- L8: `QS_LAUF_PATH` unlinked in `finally` — later review fix (A1): unlink only on success, error payload survives failures.
- L9: context managers for `json.load(open(...))`.
- L10: `with open` + fsync on rename.
- L11: skipped soll files logged in `abnahme`.
- L12: crop removal catches `OSError`.
- L13: fsync before atomic report replace.
- L14: early-break on `deckung.jsonl` deferred (size/age cap not added; reason: day filter already bounds, streaming risked partial reads).
- L15: progress hook in `abgleich`.

## Stats publisher

- `core/statistik.py`: rolling 24 h in-memory window; versioned JSON payload
  (`version`, `ts`, `window_hours`, `events`, `by_hour[24]`, `by_person`,
  `unknown`, `by_camera`, `conf_buckets`); throttle 60 s / 10 events.
- `publish_statistik` retained on `<prefix>/statistik` (`verifyd/statistik`),
  gated on `cfg["mqtt"]["statistik"]`.
- `docs/mqtt-statistik.md` contract + tolerant HA consumer example.
- HA consumer contract is a separate ha-config PR (not done).

## Fork-feature port

- `pass_mqtt`/`passbild` ported from `feature/pass-mqtt-frames`
  (pass-level snapshots, contact sheets, arm fix).
- `ha_discovery` ported from `opencode/ha-mqtt-discovery` (opt-in).
- `refquelle` + `pose_wache` copied from deployed image (no git provenance).
- `deploy-combined` nav/copy deliberately NOT merged.
- Deploy gate (first deploy stopped) recorded; thin-overlay recipe used thereafter.

## Review waves

- 16 ponytail findings (A1–A5, B1–B6, C1–C4) fixed across 3 commits.
- 8 follow-ups in `972f2fc`: stranded-exit recompute, crop-delete scope,
  sentinel drain, runtime statistik toggle, plus `WorkerProzess.stop(frist_s)`.

## Tests

12 → 133 passing (7.9 s): `test_anlernen_progress`, `test_clustere_cap`,
`test_ha_discovery`, `test_live_guards`, `test_livewache_sentinel`,
`test_nav`, `test_pass_mqtt`, `test_refquelle_koerper`, `test_statistik`,
`test_wave9_fixup`, `test_web_sicherheit`.

## Deploy

- Thin-overlay recipe; image `suslik:0.1.1.120-sync-972f2fc-gpu`
  (`sha256:9fd903aab4a72290de85d43d6849f58aac534593a486ba7c11d290819c687d5f`).
- Container `44d1cc075036` (suslik), `/data` volume `gentle-otter_suslik_data`.
- Rollback scripts: `suslik-rollback-20261210-083618.sh`,
  `suslik-rollback-20261209-125604.sh` (plus 2026-12-09 10:46 deploy).
- Verification: `/health` ok=true after restart; 133 tests green.

## Push policy

Fork only (`benholl/suslik`); never push to upstream (`BennoBaer-dev/suslik`);
no PRs. Remote `origin` default; `upstream` read-only reference.

## mqtt.statistik live (2026-12-10)

Enabled in the live config `/data/config/config.json` (`mqtt.statistik: true`)
today. Backup: `/home/benh/suslik-deploy-20261210-091923/config-backup.json`.
Verify: `mosquitto_sub -t verifyd/statistik -C 1` (or paho snippet) — retained
payload `ts` reported; absent/stale right after restart is acceptable.
Turn off: set `mqtt.statistik: false` in config.json and restart.

## Deferred / open

- HA consumer PR (separate ha-config repo).
- M3 cancellation wiring into inference calls.
- L14 early-break (deferred, see above).
- M11 engine session close documented, not implemented.
- `os._exit` rollback path untested.
- Dockerfile root user (S6) still runs as root.
