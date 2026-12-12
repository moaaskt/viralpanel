---
phase: 21-homologa-o-e2e-supervisionada-telegram-publica-o
plan: 00
subsystem: publishing
tags: [facebook, meta-graph-api, reels, telegram, idempotency, pytest]

# Dependency graph
requires:
  - phase: 20-telegram-interativo-e-publica-o-oficial-nas-plataformas
    provides: PublishingService idempotency, pending_reconciliation, granular Telegram callbacks
provides:
  - FacebookPublisher (Meta Graph API v27.0 /{page_id}/video_reels START/UPLOAD/FINISH + permalink_url)
  - PlatformCredentials & Settings support for FACEBOOK_PAGE_ID and FACEBOOK_PAGE_ACCESS_TOKEN
  - PublishingService, MetadataGenerator, and Telegram granular approval for 'facebook' ('fb', 'facebook_pages')
  - Mocked unit & integration test suite covering Facebook Pages Reels and zero-regression guardrails
affects: [21-01-PLAN, publishing, telegram, homologation]

actuals:
  tokens: 11660
  tasks: 3
  commits: 3
plan_head_before: ee4f22ca9f053dfe7765023831c90181c91b98a5
plan_head_after: 0d1bdb41891640e3c612cc56ec450b44d45ea71b

tech-stack:
  added: []
  patterns:
    - "Meta Graph API v27.0 3-step Reels publishing (START -> rupload OAuth binary POST -> FINISH + permalink_url resolution)"
    - "Uncertain remote timeout after binary upload transitions to pending_reconciliation blocking blind retries"

key-files:
  created:
    - src/viralpanel/publishing/facebook.py
    - tests/test_facebook_publisher.py
  modified:
    - src/viralpanel/config.py
    - src/viralpanel/publishing/auth.py
    - src/viralpanel/publishing/__init__.py
    - src/viralpanel/publishing/base.py
    - src/viralpanel/publishing/metadata.py
    - src/viralpanel/publishing/service.py
    - src/viralpanel/telegram/approval.py
    - .env.example
    - .planning/REQUIREMENTS.md
    - tests/test_publishing_service.py
    - tests/test_telegram_approval.py
    - tests/test_phase17_fail_closed.py

key-decisions:
  - "Implementar FacebookPublisher via Meta Graph API v27.0 /{page_id}/video_reels (START -> UPLOAD em rupload.facebook.com com Authorization: OAuth -> FINISH com video_state=PUBLISHED/SCHEDULED e fallback GET /{video_id}?fields=permalink_url,status)."
  - "Converter timeouts incertos após início do upload binário no FacebookPublisher em status='pending_reconciliation' e mascarar FACEBOOK_PAGE_ACCESS_TOKEN com [REDACTED] em qualquer erro."
  - "Incluir botão granular 'Facebook 📘' (approve_platform:facebook:{run_id}) no teclado inline do Telegram mantendo compatibilidade com 'Aprovar Todas' e fail-closed de TELEGRAM_CHAT_ID."

patterns-established:
  - "Token sanitization in FacebookPublisher._sanitize_error_message redacts raw and URL-encoded tokens across HTTP/socket errors"
  - "Explicit facebook_page_id=None and facebook_page_access_token=None isolation in fail-closed Settings test fixtures"

requirements-completed: []

coverage:
  - id: D1
    description: "Settings, .env.example, PlatformCredentials, MetadataGenerator e PUB-03 configurados para Facebook Pages Reels sem expor segredos"
    requirement: PUB-03
    verification:
      - kind: unit
        ref: "tests/test_facebook_publisher.py#test_platform_credentials_and_metadata_for_facebook"
        status: pass
    human_judgment: false
  - id: D2
    description: "FacebookPublisher (Graph API v27.0 video_reels START/UPLOAD/FINISH + permalink_url), PublishingService e aprovação granular no Telegram com pending_reconciliation"
    requirement: PUB-03
    verification:
      - kind: unit
        ref: "tests/test_facebook_publisher.py#test_facebook_publisher_start_upload_finish_with_permalink"
        status: pass
      - kind: integration
        ref: "tests/test_publishing_service.py#test_publishing_service_facebook_support_idempotency_and_partial_isolation"
        status: pass
      - kind: integration
        ref: "tests/test_telegram_approval.py#test_supervised_mode_sends_video_preview_and_handles_granular_approve"
        status: pass
    human_judgment: false

duration: 8min
completed: 2026-12-09
status: complete
---

# Phase 21 Plan 00: Facebook Pages Reels Official Publisher & Telegram Integration Summary

**Adapter oficial `FacebookPublisher` via Meta Graph API v27.0 (`/{page_id}/video_reels` START/UPLOAD/FINISH), integrado ao `PublishingService` com `pending_reconciliation` e aprovação granular no Telegram**

## Performance

- **Duration:** 8 min
- **Started:** 2026-12-09T17:46:44Z
- **Completed:** 2026-12-09T17:54:02Z
- **Tasks:** 3
- **Files modified:** 14

## Accomplishments
- Configurados `facebook_page_id` e `facebook_page_access_token` em `Settings`, `.env.example` (apenas chaves vazias, sem tocar no `.env` real) e `PlatformCredentials` (`"facebook"`, `"fb"`, `"facebook_pages"`), além de geração de legendas/hashtags de Facebook Reels no `MetadataGenerator` e atualização de `PUB-03` em `REQUIREMENTS.md`.
- Criado `FacebookPublisher` (`src/viralpanel/publishing/facebook.py`) implementando o fluxo oficial em 3 etapas da Meta Graph API `v27.0` (`POST /{page_id}/video_reels` `start` -> `POST` binário para `rupload.facebook.com` com `Authorization: OAuth`, `offset: 0` e `file_size` -> `POST /{page_id}/video_reels` `finish` com `video_state="PUBLISHED"`/`"SCHEDULED"` e consulta `GET /{video_id}?fields=permalink_url,status` com fallback seguro), mascaramento de tokens (`[REDACTED]`) e transição para `pending_reconciliation` em timeouts pós-envio.
- Integrado `"facebook"` em `PublishingService` (`KNOWN_PLATFORMS`, `_normalize_platform_name`, idempotência Redis/DB) e `telegram/approval.py` (`SUPPORTED_PLATFORMS` e botão granular `"Facebook 📘"`), validado com 260 testes automatizados passando sem regressões nas Phases 19 e 20.

## Task Commits

Each task was committed atomically:

1. **Task 1: Configurar credenciais Facebook Pages, PlatformCredentials, MetadataGenerator, .env.example e PUB-03** - `a784c92` (feat)
2. **Task 2: Implementar FacebookPublisher (Graph API v27.0 video_reels), PublishingService e aprovação granular Telegram** - `a83914c` (feat)
3. **Task 3: Adicionar testes unitários e de integração mockados (FacebookPublisher, Service e Telegram)** - `0d1bdb4` (test)

## Files Created/Modified
- `src/viralpanel/publishing/facebook.py` - Adapter oficial `FacebookPublisher` para Facebook Page Reels via Meta Graph API v27.0 com sanitização de segredos e `pending_reconciliation`.
- `src/viralpanel/config.py` - Campos opcionais `facebook_page_id` e `facebook_page_access_token` em `Settings`.
- `src/viralpanel/publishing/auth.py` - Suporte a `"facebook"` (`"fb"`, `"facebook_pages"`) em `PlatformCredentials`.
- `src/viralpanel/publishing/metadata.py` - Hashtags e formatação de legenda para Facebook Reels.
- `src/viralpanel/publishing/__init__.py` - Exportação pública de `FacebookPublisher`.
- `src/viralpanel/publishing/base.py` - URL determinística de Reel para `"facebook"` no `MockPublisher`.
- `src/viralpanel/publishing/service.py` - Inclusão de `"facebook"` em `KNOWN_PLATFORMS`, normalização de aliases e instanciação de `FacebookPublisher`.
- `src/viralpanel/telegram/approval.py` - Inclusão de `"facebook"` em `SUPPORTED_PLATFORMS` e botão inline `"Facebook 📘"`.
- `.env.example` - Placeholders em branco `FACEBOOK_PAGE_ID=` e `FACEBOOK_PAGE_ACCESS_TOKEN=`.
- `.planning/REQUIREMENTS.md` - Atualização de `PUB-03` contemplando Facebook Pages Reels.
- `tests/test_facebook_publisher.py` - Contratos HTTP mockados (START/UPLOAD/FINISH, fallback GET permalink, erros 400/401/403/500 sem vazamento de token e timeout -> `pending_reconciliation`).
- `tests/test_publishing_service.py` - Testes de publicação Facebook, idempotência (`published`/`pending_reconciliation`), isolamento de falha parcial e isolamento de `Settings` sem `.env`.
- `tests/test_telegram_approval.py` - Testes do teclado granular com `"Facebook 📘"` e aprovação individual/residual (`approve_all`).
- `tests/test_phase17_fail_closed.py` - Isolamento explícito de `facebook_page_id=None` e `facebook_page_access_token=None` em `_real_mode_settings` para evitar interferência de variáveis de ambiente do host.

## Decisions Made
- Mantido `requirements-completed: []` para `PUB-03` neste plano de Wave 1 porque a homologação E2E ao vivo em PostgreSQL 16 que conclui integralmente `PUB-03` ocorre na Wave 2 (`21-01-PLAN.md`).
- Qualquer `TimeoutError` / `socket.timeout` ocorrido a partir do envio binário (`UPLOAD` ou `FINISH`) retorna `status="pending_reconciliation"` com `publication_id=video_id`, impedindo reenvio cego pelo `PublishingService`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing Critical] Isolamento explícito de variáveis de ambiente Facebook em fixtures fail-closed**
- **Found during:** Task 3 (Testes unitários e regressão completa)
- **Issue:** Fixtures de modo real (`_real_mode_settings` em `tests/test_phase17_fail_closed.py` e `Settings(..., _env_file=None)` em `tests/test_publishing_service.py`) poderiam herdar `FACEBOOK_PAGE_ID`/`FACEBOOK_PAGE_ACCESS_TOKEN` se exportados como variáveis de ambiente no processo do host durante a Wave 2.
- **Fix:** Definidos `facebook_page_id=None` e `facebook_page_access_token=None` explicitamente nas fixtures de teste fail-closed e adicionada URL determinística para `"facebook"` em `MockPublisher`.
- **Files modified:** `tests/test_phase17_fail_closed.py`, `tests/test_publishing_service.py`, `src/viralpanel/publishing/base.py`
- **Verification:** Suíte completa (`260 passed, 2 skipped`) executada e aprovada.
- **Committed in:** `a83914c`, `0d1bdb4`

---

**Total deviations:** 1 auto-fixed (1 missing critical test/mock isolation)
**Impact on plan:** Garante determinismo da suíte mesmo quando variáveis de ambiente reais de Facebook estiverem presentes na máquina na Wave 2. Zero aumento de escopo.

## Issues Encountered
None.

## User Setup Required
Para a homologação ao vivo na Wave 2 (`21-01-PLAN.md`), preencher `FACEBOOK_PAGE_ID` e `FACEBOOK_PAGE_ACCESS_TOKEN` localmente no `.env` (sem expor segredos no chat ou no Git).

## Next Phase Readiness
- Wave 1 (`21-00-PLAN.md`) concluída com 100% da suíte passando (`260 passed, 2 skipped`).
- Pronto para execução da Wave 2 (`21-01-PLAN.md`) para homologação E2E supervisionada ao vivo via Telegram e auditoria PostgreSQL 16.

## Self-Check: PASSED

- FOUND: `src/viralpanel/publishing/facebook.py`
- FOUND: `tests/test_facebook_publisher.py`
- FOUND: `.planning/phases/21-homologa-o-e2e-supervisionada-telegram-publica-o/21-00-SUMMARY.md`
- FOUND commits: `a784c92`, `a83914c`, `0d1bdb4`

---
*Phase: 21-homologa-o-e2e-supervisionada-telegram-publica-o*
*Completed: 2026-12-09*
