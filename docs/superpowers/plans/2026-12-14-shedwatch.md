# Shedwatch Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A simulated service that is overloaded on purpose, with four load-shedding strategies compared live and in a report.

**Architecture:** One asyncio process. An open-loop generator submits requests to a service with a fixed number of slots; a pure admission policy decides run, queue or reject; metrics are bucketed by arrival second. FastAPI streams them to one HTML page.

**Tech Stack:** Python 3.12, uv, asyncio, FastAPI, uvicorn, pytest + pytest-asyncio + httpx.

**Spec:** `docs/superpowers/specs/2026-12-14-shedwatch-design.md`

## Global Constraints
- 20 slots. Deadline 1.0 s from scheduled arrival. A late request counts as failed and still holds its slot until its work is done.
- Types, in priority order: `play`, `browse`, `prefetch`, `telemetry`. Normal arrivals per second: 50, 50, 70, 30.
- Work time: uniform 30-70 ms, drawn from the seeded generator with the request.
- Strategies: `none`, `limit`, `play-first`, `levels`, plus the `hard` switch on `levels`. Scenarios: `normal`, `spike` (prefetch 840/s), `slow-prefetch` (prefetch work 0.8 s), `slow-backend` (all work x4).
- `levels` thresholds: telemetry 0.60, prefetch 0.70, browse 0.85, play only when full; `hard`: 0.10 for all four. Latency target 200 ms.
- Limits and thresholds do not change after the first measured run.
- The generator is open loop. A run whose p99 dispatch lag exceeds 50 ms is invalid and prints no figures.
- A window with no arrivals of a type has no figure for it (not 0, not 100).
- `UV_CACHE_DIR=.uv-cache` inside the project. Server binds to 127.0.0.1:8002. One HTML page, no external assets.

## Review Focus
- Strategy or scenario switched mid-stress: old requests must not count in the new run (Task 5).
- A burst of completions with a long queue must not exceed 20 slots (Task 2).
- Generator falling behind: run marked invalid rather than flattering (Tasks 3, 4).
- A type with no arrivals in a window: no figure (Task 3).
- A generator or service task crashing: dashboard shows the error and no figures (Task 5).

---

### Task 1: Setup and admission policies

**Files:** Create `.gitignore`, `pyproject.toml`, `Makefile`, `shedwatch/__init__.py`, `shedwatch/config.py`, `shedwatch/policies.py`, `tests/test_policies.py`

**Interfaces (Produces):**
- `config`: `SLOTS = 20`, `DEADLINE = 1.0`, `KINDS = ("play","browse","prefetch","telemetry")`, `RATES: dict[str, float]`, `STRATEGIES`, `SCENARIOS`, `SLOW = 0.2`
- `policies.State(in_use: int, play_in_use: int, play_peak: int, slow_share: float, limit: int = 20)`
- `policies.admit(strategy: str, kind: str, state: State, hard: bool = False) -> str`: `"run"`, `"queue"` or `"reject"`; `ValueError` for unknown strategy or kind

Rules: a full service never returns `run`. `none`: queue when full. `limit`: reject when full. `play-first`: play runs if a slot is free; others only if `limit - in_use > max(0, play_peak - play_in_use)`. `levels`: non-play is rejected when `max(in_use/limit, slow_share) >= threshold`; play only when full. With `hard`, all four use `max(...) >= 0.10`.

- [ ] **Step 1:** `uv sync`; write tests: `test_none_queues_when_full`; `test_limit_rejects_any_kind_when_full`; `test_play_first_reserves_recent_play_slots` (`in_use=14, play_in_use=2, play_peak=8`: prefetch reject, play run; `play_peak=2`: prefetch run); `test_levels_sheds_lowest_first` (`in_use=13`: telemetry reject, others run; `in_use=17`: only play runs); `test_levels_latency_signal` (`in_use=0, slow_share=0.75`: telemetry and prefetch reject, browse and play run); `test_hard_sheds_play_too`; `test_unknown_names_raise`.
- [ ] **Step 2:** `uv run pytest -v`. Expected: FAIL.
- [ ] **Step 3:** Implement as a pure function.
- [ ] **Step 4:** Run. Expected: 7 passed.
- [ ] **Step 5:** Commit `"setup and admission policies"`.

### Task 2: Service

**Files:** Create `shedwatch/service.py`, `tests/test_service.py`

**Interfaces:**
- Consumes: `policies.admit`
- Produces: `service.Request(kind: str, arrival: float, work: float)`; `service.Service(strategy, hard=False, on_done: Callable[[Request, str, float], None])` where the outcome is `"ok"`, `"late"` or `"rejected"` and the float is latency from arrival; `submit(request) -> None` (never awaits); `in_use: int`; `queued: int`; `async close()` (cancel in-flight work, drop the queue, no more callbacks)

`play_peak` is the most play requests in service in the last 1 s. `slow_share` is the share of completions in the last 1 s with latency over 0.2 s, 0 when there are none. Times come from `loop.time()`.

- [ ] **Step 1:** Tests: `test_never_more_than_20_in_service` (submit 200 under `none`, sample `in_use` while draining); `test_queue_is_fifo`; `test_late_request_reports_late_and_held_its_slot` (work 1.2 s); `test_queued_request_latency_counts_from_arrival`; `test_rejected_reports_at_once`; `test_close_silences_callbacks`.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement with one task per request in service; a finishing task starts the next queued one.
- [ ] **Step 4:** Run. Expected: 6 passed.
- [ ] **Step 5:** Commit `"service with slots and deadlines"`.

### Task 3: Traffic and metrics

**Files:** Create `shedwatch/traffic.py`, `shedwatch/metrics.py`, `tests/test_traffic.py`, `tests/test_metrics.py`

**Interfaces:**
- `traffic.schedule(seed: int, scenario: str, start: float, end: float) -> list[tuple[float, str, float]]`: (offset, kind, work), sorted; Poisson arrivals per kind, each kind from its own generator so a scenario changes only what it names
- `traffic.Generator(submit: Callable[[Request], None])`: `async run(seed, scenario_at: Callable[[float], str])`; `lag_p99() -> float`; arrival is the scheduled time, not the dispatch time
- `metrics.Metrics(t0: float)`: `arrived(kind, arrival)`, `done(kind, arrival, outcome, latency)`, `window(a: float, b: float) -> dict` with `success: {kind: float | None}` (ok / arrived), `ok_per_s`, `rejected_per_s`, `play_p99: float | None` (successful play only); windows are by arrival time, in seconds after `t0`

- [ ] **Step 1:** Tests: `test_same_seed_same_schedule`; `test_spike_changes_only_prefetch_arrivals`; `test_rates_match` (30 s of normal within 10% per kind); `test_slow_scenarios_scale_work`; `test_generator_keeps_schedule_while_service_stuck` (submit that never completes: 2 s run sends within 5% of the schedule); `test_success_counts_unfinished_as_failed`; `test_no_arrivals_gives_none`.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement. The generator wakes every 5 ms and sends everything due.
- [ ] **Step 4:** Run. Expected: 7 passed.
- [ ] **Step 5:** Commit `"open-loop traffic and metrics"`.

### Task 4: Runner and report

**Files:** Create `shedwatch/runner.py`, `scripts/report.py`, `tests/test_runner.py`

**Interfaces:**
- `runner.run(strategy, scenario, seed, hard=False, normal=10.0, stress=30.0, recovery=10.0) -> dict`: `valid`, `lag_p99`, `stress` (a `Metrics.window` dict over the stress phase, or None when invalid)
- `make report`: the four strategies plus `levels (too hard)`, in the three stress scenarios, seeds 1-3 (45 runs, about 40 minutes). Writes `results.md` and `results.json` after every run: success per kind, ok/s and play p99 during stress as median (min-max) of the valid runs; invalid runs are counted and shown.

- [ ] **Step 1:** Tests with short phases (1, 3, 1 s): `test_each_scenario_gives_figures`; `test_invalid_run_has_no_figures` (force lag); `test_table_shows_invalid_count`.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement; wait 1.1 s after the last arrival before reading figures.
- [ ] **Step 4:** Run. Expected: 3 passed.
- [ ] **Step 5:** Commit `"runner and report"`. Do not run `make report` here: it needs a quiet machine and the user's say-so.

### Task 5: Live service and dashboard

**Files:** Create `shedwatch/live.py`, `shedwatch/main.py`, `shedwatch/static/index.html`, `tests/test_api.py`

**Interfaces:**
- `live.Live()`: `async start()`, `async stop()`, `async set(strategy=None, scenario=None, hard=None)`, `async reset()`, `snapshot() -> dict`: `strategy, scenario, hard, error, valid, series` (last 60 one-second points, only seconds older than 1.1 s), `ok_per_s, rejected_per_s, play_p99`
- `GET /`, `GET /events` (SSE every 0.5 s), `GET /snapshot`, `POST /control {"strategy"?, "scenario"?, "hard"?}` (`Literal` types), `POST /reset`; `make up`

A strategy or hard change and Reset start a new service and metrics. A scenario change keeps the chart, so the collapse and recovery stay visible.

- [ ] **Step 1:** Tests: `test_unknown_value_is_422_and_changes_nothing`; `test_strategy_change_discards_old_requests`; `test_scenario_change_keeps_series`; `test_crashed_task_gives_error_and_no_figures`; `test_page_served`.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement. Page as in the spec: controls, a canvas chart of success per type (play boldest), three tiles.
- [ ] **Step 4:** Run. Expected: 5 passed.
- [ ] **Step 5:** Verify in the browser: every strategy under each scenario; no console errors.
- [ ] **Step 6:** Commit `"live dashboard"`.

### Task 6: Measure and README

**Files:** Modify `README.md`

- [ ] **Step 1:** Ask the user to stop the `darkstore` containers, then `make report`.
- [ ] **Step 2:** Keep the existing problem, source and references; replace the status and plan with how to run, the real table, what follows from the rules by design, and the spec's limits.
- [ ] **Step 3:** Run the full suite. Expected: all pass. Commit `"results and README"`.
