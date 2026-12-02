---
phase: quick-261202-qct
plan: 01
subsystem: infra-api-ui
tags: [ipv4, localhost, redis, fastapi, vite, axios, react, polling]

requires: []
provides:
  - "IPv4 127.0.0.1 default connection URLs across backend Settings, .env.example, local .env, and Vite proxy"
  - "Thread-safe cached redis.Redis client keyed by redis_url with 1.0s connect/socket timeouts in GET /api/health"
  - "Axios 10s request timeout and decoupled non-blocking health checks with silent background polling across dashboard, pipeline, videos, and publications pages"
affects:
  - backend-health-check
  - frontend-dashboard-polling
  - local-dev-windows-loopback

actuals:
  tokens: 5578
  tasks: 2
  commits: 2
plan_head_before: bedc445e4c6aa4fb718a4d19dc1ecaf61b349af7
plan_head_after: e0bf4c03f4ee026eda53d6fa0295037e364c7dbc

tech-stack:
  added: []
  patterns:
    - "Module-level thread-safe Redis client cache keyed by redis_url with explicit 1.0s connect/read timeouts"
    - "Decoupled loadHealth() + hasLoadedRef-guarded silent polling in React feature pages"

key-files:
  created: []
  modified:
    - src/viralpanel/config.py
    - src/viralpanel/api/routes.py
    - .env.example
    - tests/test_api.py
    - frontend/vite.config.ts
    - frontend/src/services/api.ts
    - frontend/src/features/dashboard/index.tsx
    - frontend/src/features/pipeline/index.tsx
    - frontend/src/features/videos/index.tsx
    - frontend/src/features/publications/index.tsx

key-decisions:
  - "Schedule initial loadData/loadHealth in a guarded microtask inside useEffect and enforce consistent-type-imports + unknown catch errors across modified feature pages to eliminate ESLint react-hooks/set-state-in-effect and type-import errors in touched components."

patterns-established:
  - "Loopback IPv4 (127.0.0.1) for all local Windows Docker service URLs and Vite dev proxy targets"
  - "Non-blocking health probe pattern for ViralHeader without stalling primary page data"

requirements-completed:
  - QUICK-261202-QCT

duration: 4min
completed: 2026-12-02
status: complete
---

# Quick Task 261202-qct: Fix localhost IPv6 fallback delay and decouple dashboard health polling Summary

**Eliminated ~2050 ms Windows IPv6 `::1` loopback fallback delays across backend defaults, local `.env`, and Vite proxy targets, pooled FastAPI's `/api/health` Redis client with 1.0s timeouts, added a 10s Axios timeout, and decoupled health probes plus silent polling state across all 4 frontend feature pages.**

## Performance

- **Duration:** 4 min
- **Started:** 2026-12-02T22:01:32Z
- **Completed:** 2026-12-02T22:05:46Z
- **Tasks:** 2
- **Files modified:** 10 tracked files (+ gitignored `.env` updated in place)

## Accomplishments
- Switched default Postgres, Redis, and Celery connection URLs from `localhost` to `127.0.0.1` in `src/viralpanel/config.py`, `.env.example`, and safely in place in gitignored `.env` without printing or staging secrets.
- Added thread-safe `_redis_clients` cache and `_get_redis_client(redis_url)` in `src/viralpanel/api/routes.py` with `socket_connect_timeout=1.0` and `socket_timeout=1.0`, verified by new unit tests in `tests/test_api.py` (`8 passed`).
- Updated `frontend/vite.config.ts` proxy targets (`/api`, `/media`) to `http://127.0.0.1:8000` and set `timeout: 10000` in `frontend/src/services/api.ts`.
- Decoupled `fetchHealth()` into an independent `loadHealth()` callback and guarded `loading` with `hasLoadedRef` + `silent` parameter across `dashboard`, `pipeline`, `videos`, and `publications` pages so background polls never trigger loading spinners after initial load.

## Task Commits

Each task was committed atomically:

1. **Task 1: Switch backend and local env defaults to 127.0.0.1 and cache Redis health client** - `038f715` (fix)
2. **Task 2: Update Vite proxy to 127.0.0.1, set Axios timeout, and decouple health/polling in dashboard pages** - `e0bf4c0` (fix)

## Files Created/Modified
- `src/viralpanel/config.py` - Updated `database_url`, `redis_url`, `celery_broker_url`, and `celery_result_backend` defaults to `127.0.0.1`.
- `.env.example` - Updated example `DATABASE_URL`, `REDIS_URL`, `CELERY_BROKER_URL`, and `CELERY_RESULT_BACKEND` hosts to `127.0.0.1`.
- `.env` (gitignored, not committed) - Replaced `@localhost:5432` and `redis://localhost:6379` with `127.0.0.1` in place while preserving all credentials and unrelated keys.
- `src/viralpanel/api/routes.py` - Added `_redis_clients` cache with `_redis_clients_lock` and `_get_redis_client` (`socket_connect_timeout=1.0, socket_timeout=1.0`) used by `get_health`.
- `tests/test_api.py` - Added unit tests for IPv4 `Settings` defaults, Redis client reuse on repeated `/api/health` calls, and error handling when `ping()` raises.
- `frontend/vite.config.ts` - Updated `/api` and `/media` proxy targets to `http://127.0.0.1:8000`.
- `frontend/src/services/api.ts` - Configured `timeout: 10000` on `axios.create`.
- `frontend/src/features/dashboard/index.tsx` - Decoupled `loadHealth()`, added `hasLoadedRef` + `silent` polling guard, and kept manual `onRefresh` loading feedback.
- `frontend/src/features/pipeline/index.tsx` - Decoupled `loadHealth()`, added `hasLoadedRef` + `silent` polling guard, and kept manual `onRefresh` loading feedback.
- `frontend/src/features/videos/index.tsx` - Decoupled `loadHealth()`, added `hasLoadedRef` + `silent` parameter, and kept manual `onRefresh` loading feedback.
- `frontend/src/features/publications/index.tsx` - Decoupled `loadHealth()`, added `hasLoadedRef` + `silent` parameter, and kept manual `onRefresh` loading feedback.

## Decisions Made
- Scheduled initial `loadData(false)` and `loadHealth()` via a cleanup-guarded `Promise.resolve().then(...)` microtask inside `useEffect`, converted type-only imports to `import { type ... }`, and typed `catch (err: unknown)` in all 4 modified pages to clear ESLint `react-hooks/set-state-in-effect`, `@typescript-eslint/consistent-type-imports`, and `@typescript-eslint/no-explicit-any` errors in touched pages.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Resolved ESLint `react-hooks/set-state-in-effect` and type/any lint errors in modified feature pages**
- **Found during:** Task 2 (verification with `npm.cmd --prefix frontend run lint`)
- **Issue:** Calling `loadData(false)` directly in `useEffect` triggered `react-hooks/set-state-in-effect`, alongside `consistent-type-imports` and `catch (err: any)` lint errors in the 4 modified feature pages.
- **Fix:** Scheduled mount fetch in a cleanup-guarded `Promise.resolve().then(...)`, switched type imports to `type`, and narrowed `catch (err: unknown)` with `err instanceof Error`.
- **Files modified:** `frontend/src/features/dashboard/index.tsx`, `frontend/src/features/pipeline/index.tsx`, `frontend/src/features/videos/index.tsx`, `frontend/src/features/publications/index.tsx`
- **Verification:** `npx.cmd --prefix frontend eslint` passed with 0 errors on all 4 pages and `vite.config.ts`; `npm.cmd --prefix frontend run build` succeeded (`exit 0`).
- **Committed in:** `e0bf4c0` (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (1 Rule 1 correctness/lint fix in modified pages)
**Impact on plan:** Zero scope creep; kept out-of-scope pre-existing lint errors in `viral-header.tsx` and `Record<string, any>` in `api.ts` untouched to avoid breaking `tsc -b` on untyped metric fields.

## Issues Encountered
- `npm.cmd --prefix frontend run lint` across the entire `frontend/` workspace still reports 4 pre-existing `@typescript-eslint/no-explicit-any` / `consistent-type-imports` errors: 2 in untouched `frontend/src/components/layout/viral-header.tsx` (lines 7, 34) and 2 on `Record<string, any>` in `frontend/src/services/api.ts` (lines 32, 40). All 4 dashboard feature pages and `vite.config.ts` report 0 ESLint errors.

## Verification Results
- `.venv/Scripts/python.exe -m pytest tests/test_api.py -q`: `8 passed in 1.18s` (exit code 0).
- `npm.cmd --prefix frontend run build`: `tsc -b && vite build` succeeded (`✓ built in 718ms`, exit code 0).
- `npm.cmd --prefix frontend run lint`: exited with code 1 due to 4 pre-existing errors (2 in `frontend/src/components/layout/viral-header.tsx`, 2 in `frontend/src/services/api.ts`); 0 errors across `frontend/vite.config.ts` and all 4 modified feature pages.
- `git status --short`: confirmed `.env` is gitignored and untracked/unstaged.

## Self-Check: PASSED
- Verified all 10 modified tracked files exist and `.env` remains gitignored.
- Verified Task 1 commit `038f715` and Task 2 commit `e0bf4c0` are ancestors of `HEAD` (`2` commits total over `bedc445`).

---
*Phase: quick-261202-qct*
*Completed: 2026-12-02*
