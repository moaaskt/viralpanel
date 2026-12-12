# Phase 21: Homologação E2E Supervisionada (Telegram → Publicação) - Context

**Gathered:** 2026-12-07
**Status:** Ready for planning

<domain>
## Phase Boundary

Validar ponta a ponta o fluxo supervisionado ao vivo: disparo do pipeline com `TELEGRAM_SUPERVISED_MODE=true` e `PIPELINE_MOCK_MODE=false`, recebimento do preview e botões granulares no Telegram Bot real, aprovação humana via `viralpanel telegram-poll --once` (ou webhook), publicação nas plataformas sociais efetivamente configuradas no `.env` e auditoria completa de `PipelineRun` (`completed`) e `Publication` no PostgreSQL 16.

</domain>

<decisions>
## Implementation Decisions

### Escopo de Homologação Ao Vivo (`PUB-03`)
- **D-01:** Executar em modo supervisionado ao vivo com Telegram Bot real (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`) e apenas as plataformas sociais cujas credenciais estiverem configuradas no `.env` (sem exigir todas as 3 contas simultaneamente se alguma não estiver configurada).
- **D-02:** Usar `viralpanel telegram-poll --once` (ou webhook FastAPI) após o disparo do pipeline supervisionado para processar o clique humano de aprovação no Telegram real e auditar os registros `Publication` persistidos no PostgreSQL 16.
- **D-03:** Incluir checkpoint `human-action` pré-execução para o usuário garantir `.env` configurado (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` e ao menos uma plataforma social configurada) e checkpoint `human-verify` após o clique de aprovação no Telegram.
- **D-04 (Expansão Facebook Pages Reels):** Incluir suporte oficial a **Facebook Pages Reels** antes da homologação ao vivo (`21-00-PLAN.md` em Wave 1, com `21-01-PLAN.md` em Wave 2 `depends_on: ["21-00"]`):
  - `FacebookPublisher` usando Meta Graph API `v27.0` no endpoint `/{page_id}/video_reels` (fluxo oficial em 3 passos: `START` -> upload binário para `rupload.facebook.com/video-upload/v27.0/{video_id}` com `Authorization: OAuth` -> `FINISH` com `video_state="PUBLISHED"` e obtenção de `permalink_url` via resposta ou `GET /{video_id}?fields=permalink_url,status`).
  - Credenciais seguras via `FACEBOOK_PAGE_ID` e `FACEBOOK_PAGE_ACCESS_TOKEN` em `Settings` e `PlatformCredentials`.
  - Integração em `PublishingService` (`KNOWN_PLATFORMS`), `MetadataGenerator` e aprovação granular no Telegram (`SUPPORTED_PLATFORMS` com botão individual `"Facebook"` e inclusão em `"Aprovar Todas"`).
  - Atualização de `PUB-03` em `REQUIREMENTS.md` e `.env.example`, preservando integralmente as decisões e garantias das Phases 19 e 20 (`pending_reconciliation`, idempotência atômica e `TELEGRAM_CHAT_ID` fail-closed).

</decisions>

<canonical_refs>
- `.planning/ROADMAP.md` — Goal e escopo da Phase 21
- `.planning/REQUIREMENTS.md` — `PUB-03`
- `src/viralpanel/cli.py`, `src/viralpanel/tasks.py`, `src/viralpanel/telegram/service.py`, `src/viralpanel/publishing/service.py`
</canonical_refs>
