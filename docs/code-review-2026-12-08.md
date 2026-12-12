# Code review — 2026-12-08

Static, read-only review of the suslik source tree, requested after the host's
OpenCode server hung twice under memory pressure.

- **Reviewed tree:** `/home/benh/suslik`, VERSION `0.1.1.115` (git `688165b`)
- **Deployed container:** `0.1.1.117` (latest upstream release as of 2026-11-27) — line numbers here are from `0.1.1.115` and may have drifted by a few lines
- **Method:** five parallel read-only review slices (worker/compute, core service, live watchers, learning/CLIs, web/routes/infra), merged and de-duplicated below
- **Hand-verified spot checks:** `verifyd.py:2224` (`("worker", True)`), `verifyd.py:11960` (`ThreadingHTTPServer(("0.0.0.0", web_port))`), `worker_dienst.py:4893-4902` (`daemon=False` threads) — all confirmed
- **Not covered:** `core/texte/*` (translation data), web UI JavaScript, and a line-by-line pass of all 37k lines of `verifyd.py` (its boot/lifecycle/config regions were reviewed)
- **Caveat:** everything below is static analysis unless marked *verified*. Runtime behaviour was not reproduced.

Platform context: the host is memory-constrained (15.5 GiB RAM, swap chronically
saturated), so memory/resource findings are weighted accordingly.

---

## Tier 1 — Security

| # | Sev | Location | Issue | Suggested fix |
|---|-----|----------|-------|---------------|
| S1 | CRITICAL | `verifyd.py:11960` *verified* | Web UI binds `0.0.0.0:8199` with **no authentication** (no login/session anywhere). Full control (enroll, delete, config, analysis) is reachable by any network client. | Bind `127.0.0.1` by default and front it with Caddy/Tailscale (as the OpenCode server is), or add an auth token gate before `make_handler`. |
| S2 | CRITICAL | `verifyd.py:32427-32442` | `/upload` parses `int(Content-Length)` with no lower bound. A negative value makes `rfile.read(n)` read to EOF, bypassing the 15 MB cap → unbounded memory. | `n = max(0, min(n, 15*1024*1024))`; reject missing/invalid Content-Length. |
| S3 | HIGH | `verifyd.py:34294-34298` | `/koerperbilder/bild/` passes a URL-derived `_bkb` into `refquelle.body_image` with no visible containment in the handler. | Audit `core/refquelle.body_image` for `realpath` containment against `data_dir`. |
| S4 | MED | `verifyd.py:32484` | `do_GET` path is `urllib.unquote`'d and `/review`, `/fremde` build file paths with only `os.path.isfile`, no containment vs `data_dir`. | Anchor with `os.path.realpath` + `startswith(data_dir realpath)`. |
| S5 | MED | `verifyd.py:34750-34758` | `/vision/galerie/bild/` containment uses `os.path.normpath` (not `realpath`) and does not resolve symlinks → symlink escape. | Use `realpath` for both base and target. |
| S6 | MED | `docker/Dockerfile:113-114` | No `USER` directive — container runs as root. | Add `USER 1000` (or a suslik user) and `chown /data`. |
| S7 | LOW | `verifyd.py:29286-29301` | `_body_bytes` trusts Content-Length; negative CL is not normalized centrally (same class as S2). | Centralize clamped CL parsing in `_body_bytes`. |
| S8 | LOW | `docker/*.yaml` | No resource limits in the container yamls; default worker + Frigate can OOM on small hosts. | Document `mem_limit` or ship `worker: false` in defaults. |

## Tier 2 — Memory, lifecycle and boot

| # | Sev | Location | Issue | Suggested fix |
|---|-----|----------|-------|---------------|
| M1 | CRITICAL | `verifyd.py:2224` *verified* | `("worker", True)` starts the persistent multithreaded worker at boot although E2 analyze jobs are not wired into verifyd (E3). Dead weight on every install. | Default `worker: false` until E3 consumes it (or gate on a real consumer). Document the switch. |
| M2 | CRITICAL | `verifyd.py:36860` | `_sigterm` → `sys.exit(0)` runs atexit handlers, but `worker_stoppen` is never registered → the worker child and its ONNX/OpenVINO models can survive container stop/restart as orphans. | `atexit.register(svc.worker_stoppen)` in `main()` after `svc` exists (idempotent; already called in the restart path). |
| M3 | HIGH | `worker_dienst.py:4893-4902` *verified* | Compute/background threads are `daemon=False`. `beenden()` joins with a timeout but cannot cancel a blocked inference → a hung job leaves live threads/process. | `daemon=True` (or force-kill after the join timeout) and make job cancellation reach the inference call. |
| M4 | HIGH | `worker_dienst.py:2054-2055` | `schlange`/`bg_schlange` are unbounded `queue.Queue`s — no backpressure when producers outrun consumers. | Bounded queues (`maxsize` tied to thread count), blocking enqueue with timeout. |
| M5 | HIGH | `core/livewache.py:4056` | `_mqtt_q = queue.SimpleQueue()` is unbounded; every alert/appearance-end enqueues → memory growth under alert bursts. | `queue.Queue(maxsize=N)` + `put_nowait` with drop counter. |
| M6 | HIGH | `core/livewache.py:5746` | A fresh thread per appearance (`live-melde-*`) and per stop (`live-stopp-*`); `_melde_threads` is pruned only on the next registration → unbounded growth (623 threads observed live). | Reuse a bounded executor, or join+prune on every registration. |
| M7 | HIGH | `core/livewache.py:4049-4050` | `_melde_threads` accumulates dead threads; `stop()` joins each with 10 s → shutdown latency and stale refs. | Filter `is_alive()` on append and in status; shorter per-thread join budget. |
| M8 | HIGH | `verifyd.py:37056-37095` | The long `start_*` sequence after the selfcheck is not wrapped in try/except (unlike the worker step). One failing starter aborts the rest and leaves a half-started service that still enters the poll loop. | Wrap each `svc.start_*()` with try/except+log, matching the worker step. |
| M9 | HIGH | `verifyd.py:36736` | `worker_dienst_starten()` runs inside `startup_selfcheck` and can block boot for `job_deadline` (minutes) on a hung worker, while the web thread is up but the service is not polling. | Short separate boot deadline, or move the ping after `ready` / make it async with a watchdog. |
| M10 | MED | `worker_dienst.py:4928-4940` | Shutdown waits for `offen_n()` then joins; a job stuck in inference can exceed the deadline and strand sessions/threads. | Drain with deadline, then force-exit; log stranded job ids. |
| M11 | MED | `engine_ov.py:1038-1043`, `engine_cuda.py:479` | ONNX/OpenVINO sessions are cached process-wide (`bestand` singleton) and never explicitly closed; geometry eviction does not release ORT sessions. | Close on eviction/teardown, or document process-lifetime ownership. |
| M12 | MED | `verifyd.py:37081` | `prewarm_views(svc)` eagerly warms case-file/person-name/reading-copy caches at every boot, adding model/IO load before any consumer exists. | Make it lazy (first request) or gate behind a config flag. |
| M13 | MED | `verifyd.py:15333` | `worker_dienst_starten` swallows failures and returns False, but the boot log still says the worker "will start with the first job" — masking a permanently broken worker. | Set a durable flag and surface it in `/health`. |
| M14 | MED | `core/lebenszeichen.py:98` | `cfg.get("worker", True)` assumes the worker is on; with `worker: false` the `plaetze` deadline falls back to `analyse_timeout_s` only if that key exists. | `setdefault` a sane `analyse_timeout_s` in `load_config`. |
| M15 | LOW | `engine_cpu.py:332-399` | CPU/OpenVINO thread counts come from `_threads_bestimmen` + `cpu_threads` (0=auto), compounding ORT intra-op pools across sessions. | Cap intra-op threads to a small fixed value; reuse one session pool. |
| M16 | LOW | `worker_dienst.py:3736-3747` | `_schlange_fahren` catches `BaseException` and continues; per-job cleanup (JobLog, decoder handles) is not guaranteed on every exception path. | `finally`-close job-local resources before `_abmelden`. |
| M17 | LOW | `verifyd.py:12016`, `verifyd.py:14022` | `start_selbstwache` / `start_live_aufsicht` autostart live watchers/supervisor even when no live guard is enabled (keeps ~600 threads alive). | Check enabled guards before autostart; skip the supervisor when none are enabled. |

## Tier 3 — Learning and CLIs

| # | Sev | Location | Issue | Suggested fix |
|---|-----|----------|-------|---------------|
| L1 | HIGH | `anlernen.py:1052-1076` | `clustere` allocates an n×n float64 SUM with no input cap → OOM on a large pool. | Cap n or stream the matrix (S, M are already freed). |
| L2 | MED | `sync_refs.py:640-652` | `cmd_import` does `r.read()` per file with no size cap — an oversized Frigate face spikes RAM. | Stream to disk in chunks / enforce a max size. |
| L3 | MED | `anlernen.py:3679` | `gruppen_sichtung` falls back to `cv2.imread` per crop in a loop; many crops can pile up. | Keep embeddings cached; make the fallback rare. |
| L4 | MED | `anlernen.py:3475` | `_norm_nachmessen` runs `cv2.imread` + embedder per member, repeatedly across the review. | Reuse the cached norm; keep the `_norm_lohnt` gate. |
| L5 | MED | `sync_refs.py:805-890` | `_gesicht_pruefen` keeps 5 ONNX sessions alive for the process lifetime, loaded even for export-only runs. | Explicit release on CLI exit. |
| L6 | MED | `anlernen.py:3165-3166` | Two `os.listdir` walks per person with substring filtering; unbounded directory walk. | `scandir` in a single pass. |
| L7 | MED | `anlernen.py:2046-2127` | `bild_metriken` runs detect+align per image and is called repeatedly in fallback paths. | Cache by `ref_id`. |
| L8 | LOW | `anlernen.py:2561-2592` | `QS_LAUF_PATH` is left behind on exception (error written) but only unlinked on success; stale progress misleads the UI. | Unlink in `finally`. |
| L9 | LOW | `anlernen.py:1196`, `anlernen.py:1206` | `json.load(open(...))` without a context manager; handle leak on parse error. | Use `with open(...)`. |
| L10 | LOW | `anlernen.py:2700-2733` | `json.load(open(q))` without context; rename without fsync. | `with open` + fsync. |
| L11 | LOW | `abnahme.py:229-235` | `andere_soll_staende` silently skips unreadable soll files. | Log the skipped filename. |
| L12 | LOW | `anlernen.py:1774` | `os.remove` of a crop: `FileNotFoundError` is caught but permission errors propagate mid-loop. | Catch `OSError`. |
| L13 | LOW | `sync_refs.py:1010-1038` | Report is written atomically but without fsync; a crash can lose the last report. | fsync before replace. |
| L14 | LOW | `anlernen.py:2972-3000` | `vorschlaege_person` reads `deckung.jsonl` fully; no size/age cap beyond the day filter. | Stream with early break. |
| L15 | LOW | `sync_refs.py:456-536` | `abgleich` loops over all persons/rids without a progress callback. | Add a progress hook. |

## Tier 4 — Live watchers (non-issues, for the record)

Checked and found bounded/healthy: `fps_fenster` (`livewache.py:6150`), `fr_queue`
(`livewache.py:4094`, bounded with drop+count), `stop()` (`livewache.py:4230`,
10 s joins reasonable), reconnect backoff 5 s→60 s with reset after 30 s stable
(`livewache.py:4770`), per-job temp reader with `kill()` in `finally`
(`livewache.py:4980`), `core/dateiprobe.py` (no threads/queues), `face_audit.py`
(WeakSet-guarded multi-instance, cached sessions).

One remaining MED: `core/livewache.py:4382` — camera add allocates a `Kachel` +
reader thread and removal spawns a separate cleanup thread; rapid add/remove can
pile up threads. Serialize removals or reuse the stop thread.

## Structural observations

- **Tests:** only `tests/test_nav.py` and `tests/test_ui_copy.py` exist for a ~134-file,
  ~100k-line codebase. None of the findings above are covered by tests.
- **`verifyd.py`** is a single 37k-line module; the boot/lifecycle paths alone span
  thousands of lines, which is what makes issues like M2/M8 easy to miss.

---

*Generated from a read-only review session. Nothing in this repository was changed
by the review; this file is the only addition.*
