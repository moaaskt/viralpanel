---
phase: "21"
slug: "homologa-o-e2e-supervisionada-telegram-publica-o"
status: draft
nyquist_compliant: false
wave_0_complete: true
created: "2026-12-07"
---

# Phase 21 — Validation Strategy

## Test Infrastructure
- **Framework:** pytest 9.2.0 + CLI E2E supervisionado ao vivo
- **Quick run command:** `.venv\Scripts\pytest.exe -q tests/test_telegram_approval.py tests/test_publishing_service.py`
- **Full suite command:** `.venv\Scripts\pytest.exe -q`

## Per-Task Verification Map
| Task ID | Plan | Wave | Requirement | Automated Command | Status |
|---|---|---|---|---|---|
| 21-01-01 | 01 | 1 | PUB-03 | Preflight `.env` (`PIPELINE_MOCK_MODE=false`, Telegram, LLM, PostgreSQL 16 `server_version_num`, Redis, >=1 plataforma configurada) | ⬜ pending |
| 21-01-02 | 01 | 1 | PUB-03 | Auditoria isolada por `run_id` (`PipelineRun`, igualdade exata dos 5 `Asset`s sem duplicatas, `Publication` real/`pending_reconciliation`/`failed`) | ⬜ pending |

**Approval:** pending
