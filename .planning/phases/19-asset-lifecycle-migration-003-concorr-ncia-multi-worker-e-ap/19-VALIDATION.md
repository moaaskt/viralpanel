---
phase: "19"
slug: "asset-lifecycle-migration-003-concorr-ncia-multi-worker-e-ap"
status: draft
nyquist_compliant: false
wave_0_complete: true
created: "2026-12-02"
---

# Phase 19 — Validation Strategy

## Test Infrastructure
- **Framework:** pytest 9.2.0
- **Quick run command:** `.venv\Scripts\pytest.exe -q tests/test_migrations.py tests/test_storage.py tests/test_discovery_service.py tests/test_celery_tasks.py tests/test_api.py`
- **Full suite command:** `.venv\Scripts\pytest.exe -q`

## Per-Task Verification Map
| Task ID | Plan | Wave | Requirement | Scenarios Covered | Automated Command | Status |
|---|---|---|---|---|---|---|
| 19-01-01 | 01 | 1 | ASSET-01, CORE-02 | `upgrade` 003 (head), `downgrade` 002, `server_default="active"`, índices (`ix_assets_status`, `ix_source_videos_claimed_run_id`), `compare_metadata() == []` | `.venv\Scripts\pytest.exe -q tests/test_migrations.py tests/test_models.py` | ⬜ pending |
| 19-01-02 | 01 | 1 | ASSET-01 | `cleanup_old_runs(db=db)` marca `status="purged"` + `purged_at`, reconciliação idempotente de `Asset` sem arquivo no disco, retrocompatibilidade `db=None` | `.venv\Scripts\pytest.exe -q tests/test_storage.py` | ⬜ pending |
| 19-02-01 | 02 | 2 | CORE-01, CORE-02, CORE-03 | `SKIP LOCKED` (teste 2-sessões PG16 + recuperação de lease expirado), fencing token (`WHERE id=:id AND reservation_token=:token`), retry determinístico por `claimed_run_id == run.id`, `run.status == "completed"` | `.venv\Scripts\pytest.exe -q tests/test_discovery_service.py tests/test_celery_tasks.py` | ⬜ pending |
| 19-02-02 | 02 | 2 | CORE-04 | `ScriptSchema.metadata_json` na API, remoção de dead code e `db.rollback()` explícito em `SupervisionService.process_callback()` | `.venv\Scripts\pytest.exe -q tests/test_api.py tests/test_telegram_approval.py` | ⬜ pending |

**Approval:** pending
