---
phase: 19-asset-lifecycle-migration-003-concorr-ncia-multi-worker-e-ap
plan: 01
subsystem: database
tags: [alembic, sqlalchemy, postgresql, sqlite, storage, migration-003]

# Dependency graph
requires:
  - phase: 15-database-schema-integrity-postgresql-migration-tests
    provides: Immutable migrations 001/002, Alembic connection injection, and PG16 zero-drift test suite
provides:
  - Alembic Migration 003 adding Asset.status, Asset.purged_at, and SourceVideo lease/fencing columns
  - Symmetric ORM updates in Asset and SourceVideo with zero schema drift on SQLite and PostgreSQL 16
  - Asset purge lifecycle tracking and idempotent disk reconciliation in StorageManager.cleanup_old_runs()
affects:
  - 19-02 (uses SourceVideo.reservation_token, lease_expires_at, and claimed_run_id for SKIP LOCKED & retry recovery)
  - 20 (asset lifecycle visibility before/after publication)

# Actuals (#2632)
actuals:
  tokens: 4755
  tasks: 2
  commits: 3

commits: 3
plan_head_before: 71fbabe1daa6030045ce64086a2eb99bca602cdd
plan_head_after: f33d00ca0fe1e5828fbf4b47c0a66c80487aa5a2

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Alembic batch_alter_table in downgrade() after explicit drop_index for SQLite + PostgreSQL compatibility"
    - "Idempotent filesystem-to-DB asset purge reconciliation with db.rollback() on commit failure"

key-files:
  created:
    - alembic/versions/003_add_status_to_assets.py
  modified:
    - src/viralpanel/models.py
    - src/viralpanel/storage.py
    - tests/test_migrations.py
    - tests/test_models.py
    - tests/test_storage.py

key-decisions:
  - "Added Asset.status with server_default='active' and index ix_assets_status, plus Asset.purged_at and SourceVideo lease fields in Migration 003 while keeping 001/002 untouched"
  - "Preserved days_retention parameter name and db=None default in StorageManager.cleanup_old_runs() for full backward compatibility"
  - "Restricted StorageManager orphan asset reconciliation strictly to resolved absolute file_paths under self.base_dir to avoid false purges on external or placeholder records"

patterns-established:
  - "Asset lifecycle tracking: status ('active' -> 'purged') + UTC purged_at timestamp"
  - "Safe physical cleanup decoupled from DB commit failure via db.rollback() and idempotent next-run reconciliation"

requirements-completed: [ASSET-01]

coverage:
  - id: D1
    description: "Migration 003 (upgrade to 003 head, downgrade to 002) and symmetric Asset/SourceVideo ORM columns with zero schema drift on SQLite and PostgreSQL 16"
    requirement: "ASSET-01"
    verification:
      - kind: integration
        ref: "tests/test_migrations.py#test_postgres_real_migration_and_strict_zero_drift"
        status: pass
      - kind: unit
        ref: "tests/test_migrations.py#test_migration_003_upgrade_and_downgrade"
        status: pass
      - kind: unit
        ref: "tests/test_models.py#test_relationships"
        status: pass
    human_judgment: false
  - id: D2
    description: "StorageManager.cleanup_old_runs() marks removed run assets as status='purged' with purged_at and idempotently reconciles missing disk assets under base_dir"
    requirement: "ASSET-01"
    verification:
      - kind: unit
        ref: "tests/test_storage.py#test_cleanup_marks_removed_run_assets_as_purged"
        status: pass
      - kind: unit
        ref: "tests/test_storage.py#test_cleanup_reconciles_missing_disk_assets_idempotently"
        status: pass
      - kind: unit
        ref: "tests/test_storage.py#test_cleanup_rolls_back_on_db_commit_error_and_recovers"
        status: pass
    human_judgment: false

# Metrics
duration: 4min
completed: 2026-12-02
status: complete
---

# Phase 19 Plan 01: Migration 003, Modelos ORM e Ciclo de Vida de Assets Summary

**Alembic Migration 003 (`assets.status`, `assets.purged_at`, `source_videos` lease/fencing fields) with zero schema drift on PostgreSQL 16 and idempotent `StorageManager.cleanup_old_runs()` purge tracking**

## Performance

- **Duration:** 4 min
- **Started:** 2026-12-02T23:47:29Z
- **Completed:** 2026-12-02T23:51:14Z
- **Tasks:** 2
- **Files modified:** 6

## Accomplishments
- Created `alembic/versions/003_add_status_to_assets.py` (`002 -> 003`) adding `assets.status` (`server_default="active"`, indexed via `ix_assets_status`), `assets.purged_at`, and `source_videos` concurrency columns (`reservation_token`, `lease_expires_at`, `claimed_run_id` indexed via `ix_source_videos_claimed_run_id`), while preserving `001` and `002` immutable.
- Updated `Asset` and `SourceVideo` in `src/viralpanel/models.py` symmetrically and verified `compare_metadata() == []` on PostgreSQL 16 (`viralpanel_test`, 0 skipped) and SQLite, plus applied `alembic upgrade head` on the runtime `viralpanel` database (`003 (head)`).
- Extended `StorageManager.cleanup_old_runs(days_retention=7, db=None)` in `src/viralpanel/storage.py` to mark removed run assets as `status="purged"` with UTC `purged_at`, idempotently reconcile missing disk assets under `self.base_dir`, call `db.rollback()` on DB errors without aborting physical cleanup, and preserve `db=None` compatibility.

## Task Commits

Each task was committed atomically:

1. **Task 1 (tracer): Migration 003 e atualização dos modelos Asset e SourceVideo** - `1040ed1` (feat)
2. **Task 2 (TDD RED): Add failing tests for StorageManager asset purge lifecycle** - `34da919` (test)
3. **Task 2 (TDD GREEN): Mark purged assets in StorageManager.cleanup_old_runs** - `f33d00c` (feat)

## Files Created/Modified
- `alembic/versions/003_add_status_to_assets.py` - Migration 003 adding asset lifecycle columns and source_video lease/fencing columns with reversible `batch_alter_table` downgrade.
- `src/viralpanel/models.py` - Added `Asset.status`, `Asset.purged_at`, `SourceVideo.reservation_token`, `SourceVideo.lease_expires_at`, and `SourceVideo.claimed_run_id`.
- `src/viralpanel/storage.py` - Added `db: Session | None = None` and `_reconcile_purged_assets()` to `StorageManager.cleanup_old_runs()`.
- `tests/test_migrations.py` - Added `test_migration_003_upgrade_and_downgrade` and updated head assertions (`003`) and index/column checks.
- `tests/test_models.py` - Added assertions for `Asset` (`status="active"`, `purged_at=None`) and `SourceVideo` lease defaults.
- `tests/test_storage.py` - Added unit tests for purge marking, idempotent orphan reconciliation, external-path isolation, and `db.rollback()` recovery.

## Decisions Made
- Used `op.drop_index` followed by `op.batch_alter_table` in `003_add_status_to_assets.py` `downgrade()` so column drops work cleanly on both SQLite and PostgreSQL 16.
- Kept `Asset.status` comparison using `Asset.status.is_distinct_from("purged")` and restricted disk existence checks to resolved absolute paths inside `self.base_dir`.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Schema `003 (head)` is active in both `viralpanel` and verified against `viralpanel_test` with zero drift.
- Plan `19-02` can immediately implement `SELECT ... FOR UPDATE SKIP LOCKED`, fencing token updates, and retry recovery using `SourceVideo.reservation_token`, `lease_expires_at`, and `claimed_run_id`.

## Self-Check: PASSED
- Files verified on disk: `alembic/versions/003_add_status_to_assets.py`, `src/viralpanel/models.py`, `src/viralpanel/storage.py`, `tests/test_migrations.py`, `tests/test_models.py`, `tests/test_storage.py`.
- Commits verified as ancestors of `HEAD`: `1040ed1`, `34da919`, `f33d00c`.
- Test suite (`tests/test_migrations.py`, `tests/test_models.py`, `tests/test_storage.py` with PostgreSQL 16 `viralpanel_test`): 18 passed, 0 failed, 0 skipped.

---
*Phase: 19-asset-lifecycle-migration-003-concorr-ncia-multi-worker-e-ap*
*Completed: 2026-12-02*
