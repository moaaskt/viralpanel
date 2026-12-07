---
phase: 20-bot-telegram-interativo-publica-o-social-oficial
plan: 02
subsystem: api
tags: [tiktok, instagram, youtube, oauth2, publishing, redis, postgresql, idempotency]

requires:
  - phase: 19-schema-migration-003-concurrency-storage-hardening
    provides: Asset lifecycle and IdempotencyManager distributed Redis locks
  - phase: 20-bot-telegram-interativo-publica-o-social-oficial
    provides: Granular per-platform Telegram callback dispatch (20-01)
provides:
  - TikTokPublisher 2-step Content Posting API v2 upload (init + binary chunked PUT 5MB-64MB + status/fetch polling)
  - InstagramPublisher Meta Graph API v21.0 resumable upload (rupload.facebook.com + IN_PROGRESS/FINISHED/ERROR polling + media_publish)
  - YouTubePublisher OAuth 2.0 refresh_token exchange with expires_at caching, single HTTP 401 retry, and multipart/related upload
  - PublishingService.publish_asset(..., platforms=...) with IdempotencyManager lock, PostgreSQL SELECT FOR UPDATE on Asset, per-platform failure isolation, and pending_reconciliation timeout guard
affects: [21-homologacao-e2e-supervisionada]

actuals:
  tokens: 21142
  tasks: 1
  commits: 1
plan_head_before: 334f4c312e52cb72347c9f52786e43f146883fbc
plan_head_after: fdc11a4961dd107721515d57628998956b42c5d1

tech-stack:
  added: []
  patterns:
    - "Official social upload protocols over stdlib urllib.request: TikTok chunked PUT (5MB-64MB + Content-Range), Meta resumable upload (rupload.facebook.com + status_code polling), and Google OAuth 2.0 token caching with 60s expiry skew + single 401 retry"
    - "Dual-layer publication concurrency guard combining Redis SET NX EX (pub:{asset.id}:{platform}) and PostgreSQL row-level SELECT ... FOR UPDATE on Asset"
    - "Uncertain upload/publish timeout quarantine via Publication(status='pending_reconciliation') blocking automatic duplicate re-uploads alongside status='published'"
    - "Outbound credential redaction across HTTP/network exception messages preventing access_token, refresh_token, and client_secret disclosure"

key-files:
  created: []
  modified:
    - src/viralpanel/config.py
    - src/viralpanel/publishing/tiktok.py
    - src/viralpanel/publishing/instagram.py
    - src/viralpanel/publishing/youtube.py
    - src/viralpanel/publishing/service.py
    - tests/test_publishers.py
    - tests/test_publishing_service.py

key-decisions:
  - "D-03: Implement official binary upload and OAuth flows in TikTokPublisher (chunked PUT + status/fetch polling), InstagramPublisher (resumable upload + FINISHED polling + media_publish), and YouTubePublisher (OAuth2 refresh_token cache with expires_at + single 401 retry)"
  - "D-03: Guard PublishingService.publish_asset(..., platforms=...) with IdempotencyManager.acquire_lock('pub:{asset.id}:{platform}') + PostgreSQL SELECT ... FOR UPDATE on Asset, isolating per-platform failures and persisting pending_reconciliation on uncertain timeouts"
  - "D-04: Validate all three publishers and PublishingService concurrency/timeout/isolation contracts via mocked HTTP and FakeRedis unit tests without live social posts"

patterns-established:
  - "Never blindly retry social uploads or media_publish calls after an uncertain network/polling timeout; persist status='pending_reconciliation' and block automatic duplicate re-uploads"
  - "Sanitize HTTPError and network exception messages in all social publishers to redact Bearer/OAuth tokens, URL-encoded query tokens, refresh tokens, and client secrets"

requirements-completed: [PUB-02]

coverage:
  - id: D1
    description: "TikTokPublisher binary chunked PUT upload (5MB-64MB bounds, Content-Range, Content-Length, final chunk) and /v2/post/publish/status/fetch/ polling"
    requirement: PUB-02
    verification:
      - kind: unit
        ref: "tests/test_publishers.py#test_tiktok_publisher_single_chunk_and_status_polling"
        status: pass
      - kind: unit
        ref: "tests/test_publishers.py#test_tiktok_publisher_multi_chunk_respects_5mb_limit_and_final_chunk"
        status: pass
      - kind: unit
        ref: "tests/test_publishers.py#test_tiktok_publisher_errors_incomplete_failed_rate_limit_and_timeout"
        status: pass
    human_judgment: false
  - id: D2
    description: "InstagramPublisher resumable upload to rupload.facebook.com (Authorization: OAuth, offset, file_size), IN_PROGRESS/FINISHED/ERROR/timeout polling, and /media_publish"
    requirement: PUB-02
    verification:
      - kind: unit
        ref: "tests/test_publishers.py#test_instagram_publisher_resumable_upload_and_polling_success"
        status: pass
      - kind: unit
        ref: "tests/test_publishers.py#test_instagram_publisher_error_status_polling_timeout_incomplete_and_429"
        status: pass
    human_judgment: false
  - id: D3
    description: "YouTubePublisher OAuth 2.0 refresh_token exchange with access_token + expires_at caching, single HTTP 401 retry, and multipart/related upload"
    requirement: PUB-02
    verification:
      - kind: unit
        ref: "tests/test_publishers.py#test_youtube_publisher_caches_access_token_until_near_expiry"
        status: pass
      - kind: unit
        ref: "tests/test_publishers.py#test_youtube_publisher_retries_once_on_http_401_and_handles_errors"
        status: pass
    human_judgment: false
  - id: D4
    description: "PublishingService.publish_asset(..., platforms=...) filtering, per-platform failure isolation, IdempotencyManager + PostgreSQL SELECT FOR UPDATE concurrency guard, and pending_reconciliation timeout quarantine"
    requirement: PUB-02
    verification:
      - kind: unit
        ref: "tests/test_publishing_service.py#test_publishing_service_filters_platforms_accurately"
        status: pass
      - kind: unit
        ref: "tests/test_publishing_service.py#test_publishing_service_isolates_per_platform_failures"
        status: pass
      - kind: unit
        ref: "tests/test_publishing_service.py#test_publishing_service_uncertain_timeout_persists_pending_reconciliation_and_blocks_reupload"
        status: pass
      - kind: unit
        ref: "tests/test_publishing_service.py#test_publishing_service_atomic_idempotency_lock_blocks_concurrent_publications"
        status: pass
      - kind: unit
        ref: "tests/test_publishing_service.py#test_publishing_service_executes_select_for_update_on_postgresql_dialect"
        status: pass
    human_judgment: false

duration: 17min
completed: 2026-12-07
status: complete
---

# Phase 20 Plan 02: Publicação Social Oficial & Filtro Granular de Plataformas Summary

**Official binary upload and OAuth 2.0 adapters for TikTok Content Posting API v2 (chunked PUT + status polling), Meta Graph API v21.0 Reels (resumable `rupload.facebook.com` + `FINISHED` polling), and YouTube Data API v3 (`refresh_token` cache + single `401` retry) orchestrated by `PublishingService.publish_asset(..., platforms=...)` with Redis/PostgreSQL concurrency guards and `pending_reconciliation` timeout quarantine**

## Performance

- **Duration:** 17 min
- **Started:** 2026-12-07T03:57:45Z
- **Completed:** 2026-12-07T04:15:00Z
- **Tasks:** 1
- **Files modified:** 7

## Accomplishments
- Consolidated `TikTokPublisher` to perform official 2-step `FILE_UPLOAD` (`POST /v2/post/publish/video/init/` -> streaming binary `PUT <upload_url>` respecting `5MB–64MB` chunk bounds, `Content-Range`, `Content-Length`, and merged final chunk -> bounded `POST /v2/post/publish/status/fetch/` polling).
- Consolidated `InstagramPublisher` to create `upload_type=resumable` Reels containers, upload binary streams to `rupload.facebook.com` (`Authorization: OAuth`, `offset: 0`, `file_size`), poll `GET /{creation_id}?fields=status_code` across `IN_PROGRESS` states with explicit `ERROR` and `max_poll_attempts` handling, and publish via `POST /{account_id}/media_publish`.
- Consolidated `YouTubePublisher` to exchange `refresh_token` at `POST https://oauth2.googleapis.com/token` (`application/x-www-form-urlencoded`), cache `access_token` with `expires_at` (`expires_in` minus 60s skew), retry once with a fresh token on `HTTP 401` from `UPLOAD_ENDPOINT`, and redact all OAuth secrets from error messages (`T-20-04`).
- Extended `PublishingService.publish_asset(..., platforms=...)` with granular platform filtering, `IdempotencyManager.acquire_lock(f"pub:{asset.id}:{platform}")`, PostgreSQL `SELECT ... FOR UPDATE` on `Asset`, per-platform failure isolation, and `Publication(status="pending_reconciliation")` persistence/re-upload blocking on uncertain upload or publish timeouts.
- Added 17 comprehensive mocked HTTP contract and concurrency unit tests in `tests/test_publishers.py` and `tests/test_publishing_service.py` covering chunk calculations, resumable headers, OAuth caching, `401` single retry, `429` rate limits, incomplete payloads, thread concurrency, `SELECT ... FOR UPDATE`, failure isolation, and `pending_reconciliation`.

## Task Commits

Each task was committed atomically:

1. **Task 1: Consolidate TikTok, Instagram, and YouTube official upload flows + PublishingService platforms filter** - `fdc11a4` (feat)

## Files Created/Modified
- `src/viralpanel/config.py` - Added `youtube_client_id` setting to `Settings` for Google OAuth 2.0 `refresh_token` exchange.
- `src/viralpanel/publishing/tiktok.py` - Implemented chunk planner (`5MB–64MB`), streaming `PUT` upload with `Content-Range`/`Content-Length`, `/v2/post/publish/status/fetch/` polling, timeout classification, and token redaction.
- `src/viralpanel/publishing/instagram.py` - Implemented `upload_type=resumable` container creation, `rupload.facebook.com` binary upload, bounded `status_code` polling (`IN_PROGRESS`/`FINISHED`/`ERROR`), `/media_publish`, and token redaction.
- `src/viralpanel/publishing/youtube.py` - Implemented OAuth 2.0 `refresh_token` exchange at `oauth2.googleapis.com/token`, `expires_at` token caching, single `HTTP 401` retry on multipart upload, and credential redaction.
- `src/viralpanel/publishing/service.py` - Added `platforms` filter, `IdempotencyManager` lock (`pub:{asset.id}:{platform}`), PostgreSQL `SELECT ... FOR UPDATE` on `Asset`, per-platform failure isolation, and `pending_reconciliation` persistence/blocking.
- `tests/test_publishers.py` - Mocked HTTP contract tests for TikTok chunking/polling, Meta resumable/polling, YouTube OAuth cache + `401` retry, `429` rate limits, incomplete responses, timeouts, and secret redaction.
- `tests/test_publishing_service.py` - Unit and concurrency tests for `platforms` filtering, per-platform failure isolation, `FakeRedis` lock contention, PostgreSQL `FOR UPDATE`, and `pending_reconciliation` quarantine.

## Decisions Made
- Streamed TikTok chunks directly from file handles (`5MB–64MB` bounds, merging trailing `< 5MB` bytes into the final chunk per TikTok Content Posting API v2 rules) to prevent loading large video files into memory at once and avoid `< 5MB` trailing chunk rejections.
- Distinguished pre-publish container polling timeouts (`status="failed"`, since `/media_publish` was never dispatched) from post-upload / `media_publish` / multipart stream timeouts (`status="pending_reconciliation"`, where external publication state is uncertain and automatic duplicate re-uploads must be blocked).
- Supported both explicit `YOUTUBE_CLIENT_ID` (`settings.youtube_client_id`) and Google OAuth JSON client payloads in `YouTubePublisher` while keeping `Settings` backward-compatible with `None` defaults.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing Critical] Added `youtube_client_id` to `Settings` in `src/viralpanel/config.py`**
- **Found during:** Task 1 (YouTube OAuth 2.0 refresh token implementation)
- **Issue:** `Settings` had `youtube_client_secret` and `youtube_refresh_token` but lacked `youtube_client_id`, which is required for standard `application/x-www-form-urlencoded` OAuth 2.0 token refresh (`client_id`, `client_secret`, `refresh_token`, `grant_type=refresh_token`) at `https://oauth2.googleapis.com/token`.
- **Fix:** Added `youtube_client_id: str | None = None` to `Settings` in `src/viralpanel/config.py` and wired `YouTubePublisher` to resolve `client_id` from constructor args, `settings.youtube_client_id`, or JSON-formatted `youtube_client_secret`.
- **Files modified:** `src/viralpanel/config.py`, `src/viralpanel/publishing/youtube.py`
- **Verification:** `.venv\Scripts\pytest.exe -q tests/test_publishers.py tests/test_publishing_service.py tests/test_phase17_fail_closed.py` passed (`25 passed`).
- **Committed in:** `fdc11a4` (part of Task 1 commit)

---

**Total deviations:** 1 auto-fixed (1 missing critical)
**Impact on plan:** Essential for OAuth 2.0 token refresh configuration from environment variables without breaking any existing settings tests. No scope creep.

## Issues Encountered
- Initial multi-threaded concurrency test used in-memory SQLite `StaticPool` (which shares a single SQLite cursor across threads); switched that test to a file-backed SQLite database in `tmp_path` with `threading.Barrier(2)` so each worker thread uses an independent DB connection matching production multi-worker semantics.

## User Setup Required
None - no external service configuration required in Phase 20 (live credentials and E2E homologation reserved for Phase 21).

## Next Phase Readiness
- Phase 20 (`PUB-01` and `PUB-02`) is complete and verified across 56 automated tests (`test_telegram_approval.py`, `test_telegram_client.py`, `test_publishers.py`, `test_publishing_service.py`, `test_api.py`, `test_cli.py`, `test_phase17_fail_closed.py`).
- Ready for Phase 21 (`PUB-03`: live supervised E2E homologation from Telegram approval to official social publication recorded in PostgreSQL).

## Self-Check: PASSED

- Verified `.planning/phases/20-bot-telegram-interativo-publica-o-social-oficial/20-02-SUMMARY.md` and all 7 modified source/test files exist on disk.
- Verified commit `fdc11a4` is an ancestor of `HEAD`.
- Verified `.venv\Scripts\pytest.exe -q tests/test_publishers.py tests/test_publishing_service.py` passed (`17 passed`).

---
*Phase: 20-bot-telegram-interativo-publica-o-social-oficial*
*Completed: 2026-12-07*
