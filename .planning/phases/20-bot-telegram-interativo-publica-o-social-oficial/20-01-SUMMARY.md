---
phase: 20-bot-telegram-interativo-publica-o-social-oficial
plan: 01
subsystem: api
tags: [telegram, fastapi, webhook, polling, redis, idempotency]

requires:
  - phase: 19-schema-migration-003-concurrency-storage-hardening
    provides: Asset.status lifecycle and IdempotencyManager distributed Redis locks
provides:
  - 3-row granular Telegram inline approval keyboard (TikTok, Instagram, YouTube, Approve All, Reject) and backward-compatible parser
  - TelegramClient.get_updates(offset, timeout) with bot token redaction on HTTP/network errors
  - Fail-closed TELEGRAM_CHAT_ID validation, final_asset_id binding, reject/approve precedence, and bounded Redis-locked callback deduplication in SupervisionService
  - FastAPI POST /api/telegram/webhook endpoint with fail-closed X-Telegram-Bot-Api-Secret-Token verification before payload parsing
  - CLI subcommand viralpanel telegram-poll with incremental offset and shared idempotency guard
affects: [20-02, 21-homologacao-ao-vivo]

actuals:
  tokens: 20723
  tasks: 2
  commits: 2
plan_head_before: b9d5ee8174be763310a7df2d3991fa13498eb484
plan_head_after: 0763f5bb0b55f253d6506ab0606745e89c77d81f

tech-stack:
  added: []
  patterns:
    - "Two-layer fail-closed Telegram webhook security: constant-time X-Telegram-Bot-Api-Secret-Token check before JSON body parsing + strict TELEGRAM_CHAT_ID check in SupervisionService"
    - "Cross-worker callback deduplication combining Redis SET NX EX (IdempotencyManager tg:cb:{callback_key}, 24h TTL) and bounded run_metadata['processed_callbacks'] retention (max 50 entries)"
    - "Signature-inspected PublishingService dispatch supporting granular platforms=[platform] and legacy stubs seamlessly"

key-files:
  created: []
  modified:
    - src/viralpanel/config.py
    - src/viralpanel/telegram/approval.py
    - src/viralpanel/telegram/client.py
    - src/viralpanel/telegram/service.py
    - src/viralpanel/api/routes.py
    - src/viralpanel/cli.py
    - tests/test_telegram_approval.py
    - tests/test_telegram_client.py
    - tests/test_api.py
    - tests/test_cli.py

key-decisions:
  - "D-01: Expose both POST /api/telegram/webhook (FastAPI) and viralpanel telegram-poll (CLI getUpdates) sharing SupervisionService.process_telegram_update and Redis idempotency locks"
  - "D-02: Validate X-Telegram-Bot-Api-Secret-Token via hmac.compare_digest prior to JSON parsing on webhook, followed by fail-closed TELEGRAM_CHAT_ID validation before any DB write or publication"
  - "Bind Telegram approvals strictly to PipelineRun.final_asset_id (blocking missing or purged assets) and enforce reject/approve precedence so rejected runs cannot be published by stale callbacks"

patterns-established:
  - "Lazy PublishingService instantiation in webhook and CLI polling so reject/ignored/unauthorized callbacks never fail when social credentials are unconfigured"
  - "Token redaction on urllib.error.HTTPError and URLError in TelegramClient to prevent TELEGRAM_BOT_TOKEN leakage in logs"

requirements-completed: [PUB-01]

coverage:
  - id: D1
    description: "Granular 3-row Telegram inline keyboard (TikTok, Instagram, YouTube, Approve All, Reject) and backward-compatible callback parser"
    requirement: PUB-01
    verification:
      - kind: unit
        ref: "tests/test_telegram_approval.py#test_build_approval_inline_keyboard_emits_three_granular_rows"
        status: pass
      - kind: unit
        ref: "tests/test_telegram_approval.py#test_parse_approval_callback_data_granular_and_backward_compatible"
        status: pass
    human_judgment: false
  - id: D2
    description: "Fail-closed TELEGRAM_CHAT_ID check, atomic Redis callback deduplication, bounded 50-entry retention, final_asset_id binding, and reject/approve precedence"
    requirement: PUB-01
    verification:
      - kind: unit
        ref: "tests/test_telegram_approval.py#test_fail_closed_chat_id_rejection_in_callback_and_update"
        status: pass
      - kind: unit
        ref: "tests/test_telegram_approval.py#test_atomic_idempotency_lock_blocks_concurrent_and_duplicate_callbacks"
        status: pass
      - kind: unit
        ref: "tests/test_telegram_approval.py#test_processed_callbacks_bounded_retention_window"
        status: pass
      - kind: unit
        ref: "tests/test_telegram_approval.py#test_precedence_rejected_blocks_subsequent_approve_and_approved_ignores_stale_reject"
        status: pass
    human_judgment: false
  - id: D3
    description: "FastAPI POST /api/telegram/webhook with fail-closed X-Telegram-Bot-Api-Secret-Token check and CLI viralpanel telegram-poll with incremental offset"
    requirement: PUB-01
    verification:
      - kind: integration
        ref: "tests/test_api.py#test_telegram_webhook_rejects_unset_missing_or_wrong_secret_before_parsing"
        status: pass
      - kind: integration
        ref: "tests/test_api.py#test_telegram_webhook_authorized_unauthorized_chat_idempotent_and_stale"
        status: pass
      - kind: unit
        ref: "tests/test_cli.py#test_cli_telegram_poll_once_and_incremental_offset"
        status: pass
    human_judgment: false

duration: 12min
completed: 2026-12-07
status: complete
---

# Phase 20 Plan 01: Bot Telegram Interativo Summary

**Interactive Telegram callback receiver via FastAPI webhook (`POST /api/telegram/webhook`) and CLI polling (`viralpanel telegram-poll`) with per-platform granular approval buttons, two-layer fail-closed authorization, and Redis-backed idempotent callback processing**

## Performance

- **Duration:** 12 min
- **Started:** 2026-12-07T03:37:02Z
- **Completed:** 2026-12-07T03:49:10Z
- **Tasks:** 2
- **Files modified:** 10

## Accomplishments
- Upgraded `build_approval_inline_keyboard` to emit 3 rows (`TikTok 🎵`, `Instagram 📸`, `YouTube ▶️`, `Aprovar Todas ✅`, `Rejeitar ❌`) and updated `parse_approval_callback_data` with strict format validation and backward compatibility for `approve:<run_id>`.
- Added `TelegramClient.get_updates(offset, timeout)` with `allowed_updates=["callback_query"]` and sanitized HTTP/network error handlers so `TELEGRAM_BOT_TOKEN` is never leaked in exception messages.
- Hardened `SupervisionService` with fail-closed `TELEGRAM_CHAT_ID` verification, strict `final_asset_id` asset binding, reject/approve precedence rules, `IdempotencyManager` (`tg:cb:{callback_key}`, TTL 86400s) cross-worker locking, and bounded `processed_callbacks` retention (last 50 entries).
- Added `telegram_webhook_secret` configuration and `POST /api/telegram/webhook` validating `X-Telegram-Bot-Api-Secret-Token` with `hmac.compare_digest` before reading/parsing request JSON.
- Added `viralpanel telegram-poll` CLI subcommand (`--timeout`, `--once`, `--offset`, `--max-cycles`) advancing `offset = last_update_id + 1` and sharing `SupervisionService.process_telegram_update`.

## Task Commits

Each task was committed atomically:

1. **Task 1: Granular Telegram callback protocol, fail-closed chat_id check, and get_updates()** - `650aaa9` (feat)
2. **Task 2: FastAPI webhook POST /api/telegram/webhook and CLI viralpanel telegram-poll** - `0763f5b` (feat)

## Files Created/Modified
- `src/viralpanel/config.py` - Added `telegram_webhook_secret` setting to `Settings`.
- `src/viralpanel/telegram/approval.py` - Added `ApprovalCallback` dataclass, 3-row granular inline keyboard, and strict backward-compatible callback parser.
- `src/viralpanel/telegram/client.py` - Added `get_updates(offset, timeout)` on `BaseTelegramClient`, `TelegramClient`, and `MockTelegramClient` plus bot token redaction in error handlers.
- `src/viralpanel/telegram/service.py` - Added fail-closed `TELEGRAM_CHAT_ID` check, `process_telegram_update`, Redis lock deduplication, bounded 50-entry callback history, `final_asset_id` binding, and granular platform dispatch.
- `src/viralpanel/api/routes.py` - Added `POST /api/telegram/webhook` with pre-parse secret header check and lazy `PublishingService` wiring.
- `src/viralpanel/cli.py` - Added `telegram-poll` subcommand and `run_telegram_poll` runner with incremental `offset`.
- `tests/test_telegram_approval.py` - Unit tests for granular keyboard, callback parser, fail-closed `chat_id`, Redis lock concurrency, 50-entry cap, `final_asset_id` binding, and stale callbacks.
- `tests/test_telegram_client.py` - Unit tests for `get_updates(offset, timeout)` and bot token redaction on HTTP errors.
- `tests/test_api.py` - Integration tests for `/api/telegram/webhook` (401/403 secret checks before JSON parsing, 403 unauthorized chat, 200 authorized/duplicate/stale callbacks).
- `tests/test_cli.py` - CLI tests for `telegram-poll --once` and multi-cycle `offset = last_update_id + 1` increment.

## Decisions Made
- Validated `X-Telegram-Bot-Api-Secret-Token` using `hmac.compare_digest` against raw `Request` headers before calling `request.body()` / `json.loads()`, ensuring unauthenticated requests are rejected fail-closed without JSON parsing overhead.
- Wrapped `PublishingService` lazily in webhook and CLI polling handlers so unauthorized, duplicate, ignored, or `reject` callbacks never fail when social platform credentials are not yet configured.
- Used `inspect.signature` in `SupervisionService._dispatch_publish_asset` to pass `platforms` whenever supported while maintaining compatibility with legacy 3-argument test doubles.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None.

## User Setup Required
None - no external service configuration required in Phase 20 (live credentials reserved for Phase 21).

## Next Phase Readiness
- Telegram interactive approval infrastructure (`PUB-01`) is complete and verified under mocked HTTP and FastAPI `TestClient` contracts.
- Ready for `20-02-PLAN.md` (`PUB-02`: official chunked/resumable/OAuth social publishers and `PublishingService.publish_asset(..., platforms=...)`).

## Self-Check: PASSED

- Verified `20-01-SUMMARY.md` and all modified source/test files exist on disk.
- Verified task commits `650aaa9` and `0763f5b` are ancestors of `HEAD`.
- Verified `.venv\Scripts\pytest.exe -q tests/test_telegram_approval.py tests/test_telegram_client.py tests/test_api.py tests/test_cli.py` passed (`32 passed`).

---
*Phase: 20-bot-telegram-interativo-publica-o-social-oficial*
*Completed: 2026-12-07*
