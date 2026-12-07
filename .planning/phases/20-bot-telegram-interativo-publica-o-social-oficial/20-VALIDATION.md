---
phase: "20"
slug: "bot-telegram-interativo-publica-o-social-oficial"
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-07"
---

# Phase 20 — Validation Strategy

## Test Infrastructure
- **Framework:** pytest 9.2.0
- **Quick run command:** `.venv\Scripts\pytest.exe -q tests/test_telegram_approval.py tests/test_telegram_client.py tests/test_publishers.py tests/test_publishing_service.py tests/test_api.py tests/test_cli.py`
- **Full suite command:** `.venv\Scripts\pytest.exe -q`

## Validation Boundaries (Phase 20 vs Phase 21)
- **Mocked HTTP Contracts Only:** All Phase 20 tests use mocked HTTP transports (`urllib.request` / FastAPI `TestClient`) based on official API documentation.
- **Error & Edge-Case Coverage:** Contract and unit tests must explicitly cover HTTP errors (`401`, `403`, `429` rate limits), timeouts (`pending_reconciliation` persistence and re-upload blocking), incomplete responses, bounded `processed_callbacks` retention, atomic `IdempotencyManager` lock blocking concurrent callbacks and concurrent publications, stale/duplicate Telegram callbacks, and per-platform failure isolation.
- **No Live Credentials:** No real social/Telegram credentials or live social posts are executed in Phase 20 (reserved for Phase 21).

## Per-Task Verification Map
| Task ID | Plan | Wave | Requirement | Automated Command | Status |
|---|---|---|---|---|---|
| 20-01-01 | 01 | 1 | PUB-01 | `.venv\Scripts\pytest.exe -q tests/test_telegram_approval.py tests/test_telegram_client.py` | ⬜ pending |
| 20-01-02 | 01 | 1 | PUB-01 | `.venv\Scripts\pytest.exe -q tests/test_api.py tests/test_cli.py` | ⬜ pending |
| 20-02-01 | 02 | 1 | PUB-02 | `.venv\Scripts\pytest.exe -q tests/test_publishers.py tests/test_publishing_service.py` | ⬜ pending |

**Approval:** pending
