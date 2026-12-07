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

</decisions>

<canonical_refs>
- `.planning/ROADMAP.md` — Goal e escopo da Phase 21
- `.planning/REQUIREMENTS.md` — `PUB-03`
- `src/viralpanel/cli.py`, `src/viralpanel/tasks.py`, `src/viralpanel/telegram/service.py`, `src/viralpanel/publishing/service.py`
</canonical_refs>
