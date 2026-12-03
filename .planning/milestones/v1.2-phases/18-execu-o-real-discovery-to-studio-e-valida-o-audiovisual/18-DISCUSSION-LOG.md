# Phase 18: Execução Real Discovery-to-Studio e Validação Audiovisual - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-02
**Phase:** 18-Execução Real Discovery-to-Studio e Validação Audiovisual
**Areas discussed:** Credenciais & Cookies, Execução E2E-01, Validação E2E-02

---

## Credenciais & Cookies
- **User's choice:** Checkpoint humano pré-execução (`human-action`) para configurar `GEMINI_API_KEY`/`GROQ_API_KEY` (e opcionalmente `TIKTOK_COOKIES_PATH`) no `.env` antes de rodar o pipeline real.

## Execução E2E-01
- **User's choice:** Executar `viralpanel run-pipeline --stop-after production` com `PIPELINE_MOCK_MODE=false` contra PostgreSQL 16 + Redis reais, usando Discovery automático e validando `MediaQualityValidator.validate_rendered_video() == True`.

## Validação E2E-02
- **User's choice:** Checkpoint `human-verify` ao final da Phase 18 exibindo o caminho de `final_reaction_9x16.mp4`, métricas do `MediaQualityValidator` e contagem no PostgreSQL (`2+3` `Asset`s, `0` `publications`) para aprovação visual.
