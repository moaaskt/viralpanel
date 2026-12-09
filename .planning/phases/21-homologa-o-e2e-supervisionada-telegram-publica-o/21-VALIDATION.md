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
- **Quick run command:** `.venv\Scripts\pytest.exe -q tests/test_facebook_publisher.py tests/test_telegram_approval.py tests/test_publishing_service.py`
- **Full suite command:** `.venv\Scripts\pytest.exe -q`

## Per-Task Verification Map
| Task ID | Plan | Wave | Requirement | Automated Command | Status |
|---|---|---|---|---|---|
| 21-00-01 | 00 | 1 | PUB-03 | `.venv/Scripts/python.exe -c "from viralpanel.config import Settings; from viralpanel.publishing.auth import PlatformCredentials; ..."` | ⬜ pending |
| 21-00-02 | 00 | 1 | PUB-03 | `.venv/Scripts/python.exe -c "from viralpanel.publishing import FacebookPublisher; ..."` | ⬜ pending |
| 21-00-03 | 00 | 1 | PUB-03 | `.venv\Scripts\pytest.exe -q tests/test_facebook_publisher.py tests/test_publishing_service.py tests/test_telegram_approval.py tests/test_publishers.py` | ⬜ pending |
| 21-01-01 | 01 | 2 | PUB-03 | `.venv/Scripts/python.exe -c "... PlatformCredentials.from_settings() ... SHOW server_version_num ..."` | ⬜ pending |
| 21-01-02 | 01 | 2 | PUB-03 | `.venv/Scripts/python.exe -c "... PipelineRun ... approval_status == 'awaiting_approval' ..."` | ⬜ pending |
| 21-01-03 | 01 | 2 | PUB-03 | `.venv/Scripts/python.exe -m viralpanel.cli telegram-poll --once` | ⬜ pending |
| 21-01-04 | 01 | 2 | PUB-03 | `.venv/Scripts/python.exe -c "... AUDIT_OK run_id={rid} ..."` | ⬜ pending |
| 21-01-05 | 01 | 2 | PUB-03 | `.venv/Scripts/pytest.exe -q tests/test_facebook_publisher.py tests/test_telegram_approval.py tests/test_publishing_service.py` | ⬜ pending |

**Approval:** pending
