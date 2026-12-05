---
phase: 19-asset-lifecycle-migration-003-concorr-ncia-multi-worker-e-ap
plan: 02
subsystem: concurrency-and-api
tags: [postgresql, skip-locked, fencing-token, celery, retry-recovery, fastapi, pydantic, telegram]

# Dependency graph
requires:
  - phase: 19-asset-lifecycle-migration-003-concorr-ncia-multi-worker-e-ap
    provides: Migration 003 SourceVideo lease/fencing columns (reservation_token, lease_expires_at, claimed_run_id)
provides:
  - Atomic multi-worker candidate selection via SELECT ... FOR UPDATE SKIP LOCKED with configurable leases and fencing tokens
  - Canonical PipelineRun.status = "completed" across tasks.py, cli.py, and API stats
  - Deterministic Celery retry recovery for analyzing/scripted candidates by claimed_run_id
  - ScriptSchema.metadata_json exposure in REST API and explicit db.rollback() guards in SupervisionService
affects:
  - 20 (interactive Telegram callbacks and multi-platform publishing build on clean SupervisionService and completed status)
  - 21 (E2E supervised validation relies on deterministic retry recovery and API visibility)

# Actuals (#2632)
actuals:
  tokens: 12793
  tasks: 2
  commits: 4

commits: 4
plan_head_before: d7c4904e7366168d657c24047fe2eea5d561e76a
plan_head_after: 03808413af35673f946bcdb32ee45ca12cbbd32f

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "SELECT ... FOR UPDATE SKIP LOCKED on PostgreSQL with safe SQLite fallback in DiscoveryService.select_best_candidate()"
    - "Strict fencing token predicate (WHERE id = :id AND reservation_token = :token) via fenced_update_source_in_tx / StaleReservationError"
    - "Deterministic retry recovery querying SourceVideo by claimed_run_id and status in ('analyzing', 'scripted') before discovery"

key-files:
  created: []
  modified:
    - src/viralpanel/discovery/service.py
    - src/viralpanel/scripting/service.py
    - src/viralpanel/studio/service.py
    - src/viralpanel/tasks.py
    - src/viralpanel/cli.py
    - src/viralpanel/api/schemas.py
    - src/viralpanel/telegram/service.py
    - tests/test_discovery_service.py
    - tests/test_celery_tasks.py
    - tests/test_phase17_fail_closed.py
    - tests/test_api.py
    - tests/test_telegram_approval.py

key-decisions:
  - "Enforced fencing token validation in ScriptingService and StudioService via fenced_update_source_in_tx while preserving compatibility when reservation_token is None in direct unit tests"
  - "Accepted both 'completed' and legacy mock 'success' plus 'skipped' in cli.py _cmd_run_pipeline while tasks.py exclusively persists PipelineRun.status = 'completed'"
  - "Supported both explicit existing_run_id and automatic Celery self.request.id/retries lookup to resume the exact PipelineRun and claimed SourceVideo"

patterns-established:
  - "Lease-based worker claiming: reservation_token (UUID hex) + lease_expires_at + claimed_run_id with automatic expired-lease takeover"
  - "Rollback-safe SupervisionService DB and publishing mutations"

requirements-completed: [CORE-01, CORE-02, CORE-03, CORE-04]

coverage:
  - id: D1
    description: "DiscoveryService.select_best_candidate() uses SELECT ... FOR UPDATE SKIP LOCKED on PostgreSQL, assigns reservation_token + lease_expires_at + claimed_run_id, recovers expired leases, and enforces fencing tokens"
    requirement: "CORE-02"
    verification:
      - kind: integration
        ref: "tests/test_discovery_service.py#test_postgres_select_best_candidate_two_sessions_skip_locked_and_expired_lease"
        status: pass
      - kind: unit
        ref: "tests/test_discovery_service.py#test_select_best_candidate_recovers_expired_lease_and_respects_active_lease"
        status: pass
      - kind: unit
        ref: "tests/test_discovery_service.py#test_fencing_token_blocks_stale_reservation_update"
        status: pass
      - kind: unit
        ref: "tests/test_celery_tasks.py#test_fencing_blocks_stale_worker_in_scripting_service"
        status: pass
    human_judgment: false
  - id: D2
    description: "PipelineRun.status standardized to 'completed' in tasks.py and tests"
    requirement: "CORE-01"
    verification:
      - kind: unit
        ref: "tests/test_celery_tasks.py#test_task_records_run_and_is_idempotent"
        status: pass
      - kind: unit
        ref: "tests/test_phase17_fail_closed.py#test_stop_after_production_end_to_end_via_run_pipeline_trigger_and_cli"
        status: pass
    human_judgment: false
  - id: D3
    description: "Celery retry recovery deterministically resumes analyzing and scripted candidates by claimed_run_id"
    requirement: "CORE-03"
    verification:
      - kind: unit
        ref: "tests/test_celery_tasks.py#test_trigger_daily_pipeline_retry_resumes_analyzing_candidate_by_run_id"
        status: pass
      - kind: unit
        ref: "tests/test_celery_tasks.py#test_trigger_daily_pipeline_retry_resumes_scripted_candidate_without_re_scripting"
        status: pass
    human_judgment: false
  - id: D4
    description: "ScriptSchema exposes metadata_json and SupervisionService.process_callback() has explicit db.rollback() guards without dead code"
    requirement: "CORE-04"
    verification:
      - kind: unit
        ref: "tests/test_api.py#test_api_videos_scripts_and_assets"
        status: pass
      - kind: unit
        ref: "tests/test_telegram_approval.py#test_process_callback_rolls_back_on_commit_failure"
        status: pass
      - kind: unit
        ref: "tests/test_telegram_approval.py#test_process_callback_rolls_back_on_publishing_failure"
        status: pass
    human_judgment: false

# Metrics
duration: 14 min
completed: 2026-12-03
status: complete
---

# Phase 19 Plan 02: Concorrência Multi-Worker, Retry Recovery, Status `completed` e API Summary

**Atomic PostgreSQL `SELECT ... FOR UPDATE SKIP LOCKED` candidate claiming with lease expiry & `StaleReservationError` fencing, deterministic `claimed_run_id` Celery retry recovery, canonical `PipelineRun.status = "completed"`, and `ScriptSchema.metadata_json` + rollback-safe `SupervisionService`**

## Performance

- **Duration:** 14 min
- **Started:** 2026-12-03T03:07:44Z
- **Completed:** 2026-12-03T03:21:30Z
- **Tasks:** 2
- **Files modified:** 12

## Accomplishments
- Updated `DiscoveryService.select_best_candidate(db, lease_seconds=900, run_id=None)` in `src/viralpanel/discovery/service.py` to select `pending` or expired `analyzing` candidates with `score > 0.0`, apply `.with_for_update(skip_locked=True)` on PostgreSQL, atomically assign `status="analyzing"`, `reservation_token` (UUID hex), `lease_expires_at`, and `claimed_run_id`, and enforce fencing (`WHERE id = :id AND reservation_token = :token`) via `fenced_update_source_in_tx` / `update_candidate_with_fencing` / `StaleReservationError` across `DiscoveryService`, `ScriptingService`, and `StudioService`.
- Standardized `PipelineRun.status = "completed"` in `src/viralpanel/tasks.py` (aligned with `api/routes.py`) and updated `src/viralpanel/cli.py`, `tests/test_celery_tasks.py`, and `tests/test_phase17_fail_closed.py`; added deterministic retry recovery in `_run_pipeline` and `trigger_daily_pipeline` by `claimed_run_id == run.id` and `status in ("analyzing", "scripted")`.
- Exposed `metadata_json: Optional[Dict[str, Any]] = None` on `ScriptSchema` in `src/viralpanel/api/schemas.py` and added explicit `try ... except Exception: db.rollback(); raise` transaction guards in `SupervisionService.handle_post_production()` and `SupervisionService.process_callback()` (`src/viralpanel/telegram/service.py`).
- Verified 2-session PostgreSQL 16 concurrency (`SKIP LOCKED` + expired lease recovery) and full test suite against `viralpanel_test` (`231 passed, 0 failed, 0 skipped`).

## Task Commits

Each task was committed atomically via TDD (RED → GREEN):

1. **Task 1 (TDD RED): Add failing tests for skip_locked, fencing, completed status, and retry recovery** - `7ef55cc` (test)
2. **Task 1 (TDD GREEN): Implement skip_locked, fencing tokens, completed status, and retry recovery** - `acf36b9` (feat)
3. **Task 2 (TDD RED): Add failing tests for ScriptSchema.metadata_json and process_callback rollback** - `e51de69` (test)
4. **Task 2 (TDD GREEN): Expose metadata_json in ScriptSchema and add rollback guards in SupervisionService** - `0380841` (feat)

## Files Created/Modified
- `src/viralpanel/discovery/service.py` - Added `StaleReservationError`, `fenced_update_source_in_tx`, `update_candidate_with_fencing`, `select_best_candidate(..., lease_seconds, run_id)` with PostgreSQL `skip_locked=True`, `update_candidate_fenced`, `release_candidate`, and `renew_lease_fenced`.
- `src/viralpanel/scripting/service.py` - Applied fencing validation on all `SourceVideo` status/metrics transitions (`analyzing`, `skipped_*`, `scripted`, `failed`) preserving `StaleReservationError` propagation.
- `src/viralpanel/studio/service.py` - Applied fencing validation when transitioning `SourceVideo` to `"produced"` and cleared `reservation_token`/`lease_expires_at`.
- `src/viralpanel/tasks.py` - Standardized `run.status = "completed"`, added `existing_run_id` and Celery retry `PipelineRun` lookup, and resumed `analyzing`/`scripted` candidates by `claimed_run_id`.
- `src/viralpanel/cli.py` - Accepted `"completed"` alongside `"success"` and `"skipped"` in `_cmd_run_pipeline`.
- `src/viralpanel/api/schemas.py` - Added `metadata_json: Optional[Dict[str, Any]] = None` to `ScriptSchema`.
- `src/viralpanel/telegram/service.py` - Added explicit `db.rollback()` guards on DB commits and publishing calls in `SupervisionService`.
- `tests/test_discovery_service.py` - Added expired-lease recovery, fencing token rejection, and 2-session PostgreSQL 16 `SKIP LOCKED` concurrency tests.
- `tests/test_celery_tasks.py` - Updated `"success"` -> `"completed"` assertions and added retry recovery (`analyzing` & `scripted`) and worker-race fencing tests.
- `tests/test_phase17_fail_closed.py` - Updated `"success"` -> `"completed"` assertions in `test_stop_after_production_end_to_end_via_run_pipeline_trigger_and_cli`.
- `tests/test_api.py` - Verified `ScriptSchema.metadata_json` serialization (populated dict and `None`).
- `tests/test_telegram_approval.py` - Verified `db.rollback()` on commit failure and publishing failure in `SupervisionService.process_callback()`.

## Decisions Made
- Used `fenced_update_source_in_tx` with `SourceVideo.reservation_token == expected_token` when a token is present and `SourceVideo.reservation_token.is_(None)` when `expected_token is None`, keeping direct unit tests on `ScriptingService`/`StudioService` compatible while still preventing unreserved callers from overwriting reserved DB rows.
- Kept `cli.py` `_cmd_run_pipeline` accepting `("completed", "success", "skipped")` so legacy unit test mocks returning `"success"` remain valid while production `trigger_daily_pipeline` emits `"completed"`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Updated `cli.py` `_cmd_run_pipeline` status check to accept `"completed"`**
- **Found during:** Task 1 (`trigger_daily_pipeline` status standardization)
- **Issue:** `src/viralpanel/cli.py:77` returned exit code `0` only for `("success", "skipped")`, which would cause `viralpanel run-pipeline --stop-after production` to return exit code `1` once `tasks.py` returned `"completed"`.
- **Fix:** Updated `_cmd_run_pipeline` in `src/viralpanel/cli.py` to accept `("completed", "success", "skipped")`.
- **Files modified:** `src/viralpanel/cli.py`
- **Verification:** `tests/test_phase17_fail_closed.py` (`rc == 0`) and `tests/test_cli.py` both pass.
- **Committed in:** `acf36b9`

**2. [Rule 2 - Missing Critical] Applied fencing checks in `ScriptingService` and `StudioService` transitions**
- **Found during:** Task 1 (fencing token enforcement)
- **Issue:** `ScriptingService.process` and `StudioService.produce` mutated `source.status` directly via ORM attributes, which would bypass `reservation_token` fencing if a stale worker resumed after lease expiration.
- **Fix:** Routed `SourceVideo` updates through `fenced_update_source_in_tx` and prevented generic `except Exception` from overwriting another worker's active reservation with `"failed"`.
- **Files modified:** `src/viralpanel/scripting/service.py`, `src/viralpanel/studio/service.py`
- **Verification:** `test_fencing_blocks_stale_worker_in_scripting_service` and full suite pass (`231 passed`).
- **Committed in:** `acf36b9`

---

**Total deviations:** 2 auto-fixed (1 Rule 1 bug, 1 Rule 2 missing critical)
**Impact on plan:** Both auto-fixes required for end-to-end correctness of `PipelineRun.status = "completed"` and fencing enforcement. No scope creep.

## Issues Encountered
None.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Phase 19 (`19-01` and `19-02`) is complete with `003 (head)` verified on PostgreSQL 16 (`0 skipped`), atomic `SKIP LOCKED` selection + fencing, deterministic retry recovery, canonical `completed` status, and clean `ScriptSchema` + `SupervisionService`.
- Ready for Phase 20 (Interactive Telegram Bot & Official Social Publishing).

## Self-Check: PASSED
- Files verified on disk: `src/viralpanel/discovery/service.py`, `src/viralpanel/scripting/service.py`, `src/viralpanel/studio/service.py`, `src/viralpanel/tasks.py`, `src/viralpanel/cli.py`, `src/viralpanel/api/schemas.py`, `src/viralpanel/telegram/service.py`, `tests/test_discovery_service.py`, `tests/test_celery_tasks.py`, `tests/test_phase17_fail_closed.py`, `tests/test_api.py`, `tests/test_telegram_approval.py`.
- Commits verified as ancestors of `HEAD`: `7ef55cc`, `acf36b9`, `e51de69`, `0380841`.
- Targeted suite (`tests/test_discovery_service.py`, `tests/test_celery_tasks.py`, `tests/test_phase17_fail_closed.py`, `tests/test_api.py`, `tests/test_telegram_approval.py` with PostgreSQL 16 `viralpanel_test`): 34 passed, 0 failed, 0 skipped.
- Full suite (`.venv\Scripts\pytest.exe -q --tb=short` with PostgreSQL 16 `viralpanel_test`): 231 passed, 0 failed, 0 skipped.

---
*Phase: 19-asset-lifecycle-migration-003-concorr-ncia-multi-worker-e-ap*
*Completed: 2026-12-03*
