---
phase: quick-261202-qct
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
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
autonomous: true
requirements:
  - QUICK-261202-QCT

estimate:
  tokens: 28000
  raw_tokens: 28000
  tasks: 2
  confidence: low

must_haves:
  truths:
    - "Default PostgreSQL, Redis, and Celery connection URLs in src/viralpanel/config.py, .env.example, and local .env use 127.0.0.1 instead of localhost, eliminating the ~2050 ms Windows IPv6 ::1 TCP fallback delay."
    - "GET /api/health reuses a cached redis.Redis client keyed by redis_url with socket_connect_timeout=1.0 and socket_timeout=1.0 instead of instantiating a fresh client per request."
    - "Vite dev server proxies /api and /media to http://127.0.0.1:8000, and Axios enforces timeout: 10000."
    - "Dashboard, pipeline, videos, and publications pages fetch primary domain data independently of fetchHealth(), and silent background polls do not set loading=true after data has loaded once."
  artifacts:
    - path: "src/viralpanel/config.py"
      provides: "IPv4 127.0.0.1 default connection URLs for Postgres, Redis, and Celery"
      contains: "127.0.0.1"
    - path: "src/viralpanel/api/routes.py"
      provides: "Cached Redis client helper keyed by redis_url for /api/health"
      contains: "socket_connect_timeout=1.0"
    - path: "frontend/vite.config.ts"
      provides: "IPv4 127.0.0.1 Vite proxy targets for /api and /media"
      contains: "http://127.0.0.1:8000"
    - path: "frontend/src/services/api.ts"
      provides: "Axios client configured with 10s request timeout"
      contains: "timeout: 10000"
  key_links:
    - from: "src/viralpanel/api/routes.py"
      to: "src/viralpanel/config.py"
      via: "get_settings().redis_url lookup in _get_redis_client"
      pattern: "_get_redis_client"
    - from: "frontend/vite.config.ts"
      to: "src/viralpanel/api/app.py"
      via: "Vite proxy /api and /media forwarding to http://127.0.0.1:8000"
      pattern: "http://127\\.0\\.0\\.1:8000"
    - from: "frontend/src/features/dashboard/index.tsx"
      to: "frontend/src/services/api.ts"
      via: "decoupled fetchHealth() outside primary Promise.all"
      pattern: "fetchHealth"
---

<objective>
Eliminate the ~2050 ms Windows IPv6 `::1` TCP fallback delay across backend config, local `.env`, and Vite dev proxy, cache the Redis health-check client in FastAPI, add an Axios request timeout, and decouple `/api/health` plus silent polling loading state across all 4 dashboard pages.

Purpose: On Windows, Docker Desktop binds Postgres (5432) and Redis (6379) on IPv4 `127.0.0.1` only. Using `localhost` in connection URLs and Vite proxy targets forces a ~2s IPv6 fallback per new TCP connection, while instantiating a new Redis client on every `/api/health` request and coupling `fetchHealth()` inside each page's primary `Promise.all` stalls the entire UI on every load and background poll.
Output: Fast IPv4 loopback connections, pooled `/api/health` Redis check with explicit connect/read timeouts, non-blocking health indicator updates, and flicker-free background polling verified by `tests/test_api.py` and `frontend` production build.
</objective>

<execution_context>
@~/.gemini/antigravity/gsd-core/workflows/execute-plan.md
@~/.gemini/antigravity/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@AGENTS.md
@src/viralpanel/config.py
@src/viralpanel/api/routes.py
@.env.example
@tests/test_api.py
@frontend/vite.config.ts
@frontend/src/services/api.ts
@frontend/src/features/dashboard/index.tsx
@frontend/src/features/pipeline/index.tsx
@frontend/src/features/videos/index.tsx
@frontend/src/features/publications/index.tsx
</context>

<tasks>

<task type="auto" tdd="true">
  <name>Task 1: Switch backend and local env defaults to 127.0.0.1 and cache Redis health client</name>
  <files>src/viralpanel/config.py, .env.example, .env, src/viralpanel/api/routes.py, tests/test_api.py</files>
  <behavior>
    - Test 1: `Settings(_env_file=None)` defaults for `database_url`, `redis_url`, `celery_broker_url`, and `celery_result_backend` all use host `127.0.0.1` (no `localhost`).
    - Test 2: Repeated `GET /api/health` calls for the same `redis_url` invoke `redis.Redis.from_url` only once with `socket_connect_timeout=1.0` and `socket_timeout=1.0`, reuse the cached client for `ping()`, and still return HTTP 200 with `redis: "error: ..."` if `ping()` raises.
  </behavior>
  <action>
1. In `src/viralpanel/config.py`, update `Settings` default values on lines 7-10 from `localhost` to `127.0.0.1`: `database_url = "postgresql+psycopg2://viraluser:viralpass@127.0.0.1:5432/viralpanel"`, `redis_url = "redis://127.0.0.1:6379/0"`, `celery_broker_url = "redis://127.0.0.1:6379/0"`, and `celery_result_backend = "redis://127.0.0.1:6379/0"`.
2. In `.env.example`, update `DATABASE_URL`, `REDIS_URL`, `CELERY_BROKER_URL`, and `CELERY_RESULT_BACKEND` hosts from `localhost` to `127.0.0.1`.
3. Update the gitignored `.env` file safely in place ONLY on the `DATABASE_URL`, `REDIS_URL`, `CELERY_BROKER_URL`, and `CELERY_RESULT_BACKEND` lines (replacing `@localhost:5432` with `@127.0.0.1:5432` and `redis://localhost:6379` with `redis://127.0.0.1:6379`). Preserve all credentials, API keys, tokens, and unrelated lines untouched. Never `git add` or commit `.env`.
4. In `src/viralpanel/api/routes.py`, add a thread-safe module-level cache `_redis_clients: dict[str, redis.Redis] = {}` guarded by `_redis_clients_lock = threading.Lock()` and helper `_get_redis_client(redis_url: str) -> redis.Redis` that returns an existing client for `redis_url` or creates one via `redis.Redis.from_url(redis_url, socket_connect_timeout=1.0, socket_timeout=1.0)`. Update `get_health` to call `_get_redis_client(settings.redis_url).ping()` instead of calling `redis.Redis.from_url` per request, preserving the existing `try/except` behavior (`redis_status = f"error: {exc}"`, `status="healthy" if db_status == "connected" else "degraded"`).
5. In `tests/test_api.py`, keep all existing tests intact and add unit tests covering `Settings(_env_file=None)` IPv4 defaults and `/api/health` Redis client caching + error handling (clearing `routes._redis_clients` in a fixture or `try/finally` so tests stay isolated).
  </action>
  <verify>
    <automated>.venv/Scripts/python.exe -m pytest tests/test_api.py -q</automated>
  </verify>
  <done>All tests in `tests/test_api.py` pass, `src/viralpanel/config.py`, `.env.example`, and `.env` use `127.0.0.1` for Postgres/Redis/Celery, `.env` remains gitignored/untracked, and `get_health` reuses a cached Redis client keyed by `redis_url` with 1.0s connect and socket timeouts.</done>
</task>

<task type="auto">
  <name>Task 2: Update Vite proxy to 127.0.0.1, set Axios timeout, and decouple health/polling in dashboard pages</name>
  <files>frontend/vite.config.ts, frontend/src/services/api.ts, frontend/src/features/dashboard/index.tsx, frontend/src/features/pipeline/index.tsx, frontend/src/features/videos/index.tsx, frontend/src/features/publications/index.tsx</files>
  <action>
1. In `frontend/vite.config.ts`, update `server.proxy['/api'].target` and `server.proxy['/media'].target` from `http://localhost:8000` to `http://127.0.0.1:8000`.
2. In `frontend/src/services/api.ts`, add `timeout: 10000` to `axios.create({ baseURL: '/api', timeout: 10000 })`.
3. In all four feature pages (`frontend/src/features/dashboard/index.tsx`, `frontend/src/features/pipeline/index.tsx`, `frontend/src/features/videos/index.tsx`, `frontend/src/features/publications/index.tsx`), decouple `fetchHealth()` from the primary data `Promise.all` and guard `loading` on background polls:
   - Add `hasLoadedRef = useRef(false)` and an independent `loadHealth = useCallback(async () => { ... }, [])` that calls `fetchHealth()`, sets `setHealth(hData)`, and ignores errors in a `catch` block without calling `console.*` (ESLint enforces `no-console: error`) or showing a blocking error toast.
   - Update `loadData = useCallback(async (silent = false) => { ... }, [])` so `fetchHealth()` is removed from the awaited `Promise.all` (each page awaits only its primary endpoints: `dashboard` awaits `[fetchStats(), fetchRuns(6), fetchVideos(5)]`; `pipeline` awaits `fetchRuns(50)`; `videos` awaits `fetchVideos(50)`; `publications` awaits `fetchPublications(50)`).
   - Only call `setLoading(true)` when `!silent || !hasLoadedRef.current`; set `hasLoadedRef.current = true` once the primary request succeeds; and reset `setLoading(false)` in `finally` when loading was activated.
   - On mount in `useEffect`, call `void loadData(false)` and `void loadHealth()`. In `dashboard` (`10000` ms) and `pipeline` (`8000` ms) polling `setInterval` callbacks, call `loadData(true)` and `loadHealth()` so silent background polls never toggle `loading=true` after initial load.
   - Pass `onRefresh={() => { void loadData(false); void loadHealth(); }}` to `ViralHeader` so manual refresh still triggers the loading spinner and refreshes both primary data and health.
  </action>
  <verify>
    <automated>npm.cmd --prefix frontend run build</automated>
  </verify>
  <done>Frontend TypeScript compilation and Vite production bundle (`npm.cmd --prefix frontend run build`) succeed with zero errors, Vite proxy targets `http://127.0.0.1:8000`, Axios uses `timeout: 10000`, and all 4 pages render primary data without waiting on `fetchHealth()` or flickering `loading=true` during silent background polls.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| Browser → Vite Dev Proxy → FastAPI (`127.0.0.1:8000`) | Frontend requests cross `/api` and `/media` proxy to local backend |
| FastAPI `/api/health` → Local Redis (`127.0.0.1:6379`) | Health endpoint probes local Redis using configured `redis_url` |
| Local `.env` → Git working tree | Secret credentials and API keys stored in gitignored `.env` |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-261202-01 | Information Disclosure | `.env` | high | mitigate | Update only hostnames (`localhost` -> `127.0.0.1`) on the 4 local service URLs in place without logging or printing secrets; keep `.env` gitignored and never stage or commit it. |
| T-261202-02 | Denial of Service | `src/viralpanel/api/routes.py` (`get_health`) | medium | mitigate | Reuse cached Redis connection pool keyed by `redis_url` with `socket_connect_timeout=1.0` and `socket_timeout=1.0` so stalled Redis connections fail fast instead of exhausting sockets or worker threads. |
| T-261202-03 | Denial of Service | `frontend/src/services/api.ts` | low | mitigate | Configure `timeout: 10000` on the shared Axios instance and decouple `fetchHealth()` from primary data promises so hung health probes cannot block UI rendering. |
| T-261202-SC | Tampering | npm/pip installs | low | accept | No new npm or pip dependencies are introduced by this plan. |
</threat_model>

<verification>
- Run `.venv/Scripts/python.exe -m pytest tests/test_api.py -q` and confirm all tests pass.
- Run `npm.cmd --prefix frontend run build` and confirm TypeScript + Vite build succeed cleanly.
- Run `npm.cmd --prefix frontend run lint` to confirm zero ESLint violations (`no-console`, unused vars, type imports).
- Run `git status --short` to confirm `.env` is NOT tracked or staged.
</verification>

<success_criteria>
- `src/viralpanel/config.py`, `.env.example`, `.env` (gitignored), and `frontend/vite.config.ts` all point to `127.0.0.1` instead of `localhost` for Postgres, Redis, Celery, and FastAPI proxy targets.
- `src/viralpanel/api/routes.py` caches `redis.Redis` clients by `redis_url` with `socket_connect_timeout=1.0, socket_timeout=1.0`.
- `frontend/src/services/api.ts` sets `timeout: 10000` on `axios.create`.
- `dashboard`, `pipeline`, `videos`, and `publications` decouple `fetchHealth()` from primary data loading and keep `loading` `false` during silent background polls after initial load.
- Both `.venv/Scripts/python.exe -m pytest tests/test_api.py` and `npm.cmd --prefix frontend run build` pass.
</success_criteria>

<output>
After completion, create `.planning/quick/261202-qct-fix-localhost-ipv6-fallback-delay-and-de/261202-qct-SUMMARY.md`
</output>
