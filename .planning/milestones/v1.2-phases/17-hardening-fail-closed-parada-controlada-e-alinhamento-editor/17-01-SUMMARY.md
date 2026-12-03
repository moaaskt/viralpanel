---
phase: 17-hardening-fail-closed-parada-controlada-e-alinhamento-editor
plan: 01
subsystem: infra
tags: [python, celery, cli, argparse, fail-closed, edge-tts, telegram, publishing, pytest]

# Dependency graph
requires:
  - phase: 16-infraestrutura-postgresql-16-redis-e-integridade-do-schema
    provides: Infraestrutura PostgreSQL 16 e Redis pronta para execução real do pipeline
provides:
  - Travas fail-closed em FallbackVoiceSynthesizer, PublishingService, SupervisionService e build_default_services quando PIPELINE_MOCK_MODE=false
  - Parada controlada stop_after="production" em build_default_services, _run_pipeline e trigger_daily_pipeline sem instanciar Telegram nem Publishing (0 publicações)
  - Subcomando CLI viralpanel run-pipeline --stop-after production
  - Matriz completa de testes unitários e de contrato para cenários fail-closed, bloqueio de mocks e parada controlada
affects: [17-02, 18-execucao-real-discovery-to-studio-e-validacao-audiovisual]

# Actuals (#2632)
actuals:
  tokens: 8768
  tasks: 3
  commits: 4
plan_head_before: 29ff332a44d742e21c090084e9e948812d86529a
plan_head_after: 67cb6c3cbe51ce7439d7d57a17d61ab5d6641f12

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Fail-Closed Service Wiring: adaptadores Mock* só entram na cadeia padrão quando settings.pipeline_mock_mode=True ou por injeção explícita no construtor"
    - "Controlled Stage Stop: build_default_services(stop_after='production') retorna None para SupervisionService e PublishingService, encerrando após StudioService.produce() com 0 publicações"

key-files:
  created:
    - tests/test_cli.py
    - tests/test_phase17_fail_closed.py
  modified:
    - src/viralpanel/tasks.py
    - src/viralpanel/cli.py
    - src/viralpanel/telegram/service.py
    - src/viralpanel/studio/voice.py
    - src/viralpanel/publishing/service.py
    - tests/test_studio_voice.py
    - tests/test_publishing_service.py
    - tests/test_celery_tasks.py

key-decisions:
  - "D-01/D-02/D-03: Parada controlada exposta via stop_after='production' em tasks.py e cli.py ('viralpanel run-pipeline --stop-after production'), pulando instanciação de SupervisionService e PublishingService e encerrando com PipelineRun.stage='production', status='success', SourceVideo.status='produced' e 0 publicações"
  - "D-04/D-05/D-06: Travas fail-closed estritas quando PIPELINE_MOCK_MODE=false em FallbackVoiceSynthesizer (bloqueia MockVoiceSynthesizer), PublishingService._build_default_publishers (bloqueia MockPublisher e exige >=1 plataforma configurada) e SupervisionService/build_default_services (exige TELEGRAM_BOT_TOKEN)"

patterns-established:
  - "Injeção explícita preservada para testes (synthesizers=[...], publishers={...}, client=MockTelegramClient()) enquanto defaults de runtime operam estritamente fail-closed sob PIPELINE_MOCK_MODE=false"

requirements-completed:
  - REAL-04
  - GUARD-01
  - GUARD-02

coverage:
  - id: D1
    description: "Parada controlada stop_after='production' em build_default_services(), _run_pipeline(), trigger_daily_pipeline() e CLI 'viralpanel run-pipeline --stop-after production' encerrando após StudioService.produce() com 0 publicações"
    requirement: GUARD-01
    verification:
      - kind: integration
        ref: "tests/test_phase17_fail_closed.py#test_stop_after_production_end_to_end_via_run_pipeline_trigger_and_cli"
        status: pass
      - kind: unit
        ref: "tests/test_cli.py#test_cli_run_pipeline_invokes_trigger_daily_pipeline_with_stop_after"
        status: pass
      - kind: integration
        ref: "tests/test_celery_tasks.py#test_trigger_daily_pipeline_stop_after_production_ends_at_studio"
        status: pass
    human_judgment: false
  - id: D2
    description: "Trava fail-closed em FallbackVoiceSynthesizer impedindo MockVoiceSynthesizer e propagando RuntimeError quando PIPELINE_MOCK_MODE=false"
    requirement: REAL-04
    verification:
      - kind: unit
        ref: "tests/test_studio_voice.py#test_fallback_voice_synthesizer_blocks_mock_when_mock_mode_false"
        status: pass
      - kind: unit
        ref: "tests/test_phase17_fail_closed.py#test_edge_tts_failure_propagates_runtime_error_without_mock_fallback"
        status: pass
    human_judgment: false
  - id: D3
    description: "Travas fail-closed em PublishingService, SupervisionService e build_default_services bloqueando MockPublisher e MockTelegramClient quando PIPELINE_MOCK_MODE=false"
    requirement: GUARD-02
    verification:
      - kind: unit
        ref: "tests/test_publishing_service.py#test_publishing_service_fail_closed_when_no_platform_configured"
        status: pass
      - kind: unit
        ref: "tests/test_publishing_service.py#test_publishing_service_instantiates_only_configured_platforms_without_mocks"
        status: pass
      - kind: unit
        ref: "tests/test_phase17_fail_closed.py#test_missing_telegram_token_fails_closed_in_supervision_and_wiring"
        status: pass
      - kind: unit
        ref: "tests/test_phase17_fail_closed.py#test_real_mode_blocks_mock_publisher_mock_telegram_and_mock_script_writer"
        status: pass
    human_judgment: false

# Metrics
duration: 12 min
completed: 2026-12-02
status: complete
---

# Phase 17 Plan 01: Hardening Fail-Closed e Parada Controlada Summary

**Blindagem fail-closed contra mocks silenciosos (`FallbackVoiceSynthesizer`, `PublishingService`, `SupervisionService`), parada controlada `stop_after="production"` com CLI `run-pipeline` e suíte de 33 testes de falha e contrato**

## Performance

- **Duration:** 12 min
- **Started:** 2026-12-02T05:34:22Z
- **Completed:** 2026-12-02T05:46:20Z
- **Tasks:** 3
- **Files modified:** 10

## Accomplishments
- Implementada parada controlada `stop_after="production"` em `build_default_services()`, `_run_pipeline()` e `trigger_daily_pipeline()` e novo subcomando CLI `viralpanel run-pipeline --stop-after production`, permitindo executar Discovery-to-Studio em modo real sem instanciar Telegram nem Publishing (`0` registros em `publications`, `PipelineRun.stage="production"`, `status="success"`, `SourceVideo.status="produced"`).
- Blindados `SupervisionService`, `FallbackVoiceSynthesizer` e `PublishingService._build_default_publishers()` para operar estritamente fail-closed quando `PIPELINE_MOCK_MODE=false`, bloqueando `MockTelegramClient`, `MockVoiceSynthesizer` e `MockPublisher` na cadeia padrão e levantando `ValueError`/`RuntimeError` na ausência de credenciais ou falha de motores reais.
- Criada matriz dedicada de testes (`tests/test_cli.py`, `tests/test_phase17_fail_closed.py` e expansões em `test_studio_voice.py`, `test_publishing_service.py`, `test_celery_tasks.py`) cobrindo 100% dos caminhos de falha e bloqueio de mocks; suíte completa do projeto verde (`204 passed`).

## Task Commits

Each task was committed atomically:

1. **Task 1: Parada controlada stop_after="production" e fail-closed em SupervisionService / tasks.py / cli.py** - `d7b2ea1` (feat)
2. **Task 2: Travas fail-closed em FallbackVoiceSynthesizer e PublishingService (RED)** - `799713f` (test)
3. **Task 2: Travas fail-closed em FallbackVoiceSynthesizer e PublishingService (GREEN)** - `3d74f5b` (feat)
4. **Task 3: Matriz completa de testes de falha, bloqueio de mocks e CLI** - `67cb6c3` (test)

## Files Created/Modified
- `src/viralpanel/tasks.py` - Suporte a `stop_after="production"` em `build_default_services()`, `_run_pipeline()` e `trigger_daily_pipeline()`, e trava fail-closed para `TELEGRAM_BOT_TOKEN` em modo real
- `src/viralpanel/cli.py` - Subcomando `run-pipeline` com `--stop-after` (`choices=["production"]`) e `--run-date`
- `src/viralpanel/telegram/service.py` - `SupervisionService.__init__()` fail-closed quando `client=None` e `PIPELINE_MOCK_MODE=false` (e remoção de retorno duplicado morto ao final de `process_callback`)
- `src/viralpanel/studio/voice.py` - `FallbackVoiceSynthesizer.__init__()` condicionando `MockVoiceSynthesizer` estritamente a `settings.pipeline_mock_mode=True`
- `src/viralpanel/publishing/service.py` - `PublishingService._build_default_publishers()` instanciando apenas plataformas configuradas sem `MockPublisher` em modo real e exigindo ao menos uma plataforma configurada
- `tests/test_cli.py` - Testes de parsing, validação de argumentos e propagação de `stop_after="production"` na CLI
- `tests/test_phase17_fail_closed.py` - Matriz completa dos 4 cenários obrigatórios de D-10 (`PIPELINE_MOCK_MODE=false` e parada controlada E2E)
- `tests/test_studio_voice.py` - Testes unitários TDD para `FallbackVoiceSynthesizer` com `pipeline_mock_mode=False` e `True`
- `tests/test_publishing_service.py` - Testes unitários TDD para `PublishingService._build_default_publishers()` sem credenciais e com credencial parcial
- `tests/test_celery_tasks.py` - Teste de contrato para `trigger_daily_pipeline` com `stop_after="production"`

## Decisions Made
- Mantida compatibilidade total com injeção explícita nos construtores (`client=...`, `synthesizers=[...]`, `publishers={...}`) e `build_default_services(mock=True)` para não quebrar nenhum dos 190+ testes unitários existentes, restringindo o bloqueio fail-closed à montagem default sob `PIPELINE_MOCK_MODE=false`.
- Em `PublishingService.__init__`, trocado `publishers or self._build_default_publishers()` por `publishers if publishers is not None else self._build_default_publishers()` para evitar que um dicionário vazio injetado caia acidentalmente no construtor default.
- Em `tasks.py`, adicionada validação explícita de `stop_after` (`Unsupported stop_after stage`) além do `choices=["production"]` do `argparse`, garantindo segurança mesmo em chamadas programáticas diretas fora da CLI (mitigação T-17-02).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Remoção de código inalcançável duplicado em SupervisionService.process_callback**
- **Found during:** Task 1 (`src/viralpanel/telegram/service.py`)
- **Issue:** As linhas 99-100 repetiam `self.notifier.notify_stage_completed(...)` e `return new_status` logo após o `return new_status` da linha 97.
- **Fix:** Removidas as duas linhas duplicadas inalcançáveis.
- **Files modified:** `src/viralpanel/telegram/service.py`
- **Verification:** `tests/test_telegram_approval.py` e `tests/test_celery_tasks.py` passaram integralmente.
- **Committed in:** `d7b2ea1` (Task 1 commit)

---

**Total deviations:** 1 auto-fixed (1 Rule 1 bug/dead code cleanup)
**Impact on plan:** Limpeza pontual sem alteração de escopo ou comportamento externo.

## Issues Encountered
- Durante a escrita inicial do teste E2E em `tests/test_phase17_fail_closed.py`, a consulta ordenou por `PipelineRun.created_at`, mas o modelo `PipelineRun` utiliza a coluna `started_at`. Ajustado imediatamente para `PipelineRun.started_at` antes do commit da Task 3.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- Serviços críticos e orquestrador agora operam 100% fail-closed sob `PIPELINE_MOCK_MODE=false` e suportam parada controlada `stop_after="production"` sem exigir tokens de Telegram ou redes sociais.
- Pronto para o Plano `17-02` (Alinhamento Editorial ZUNTO! em `gemini.py`, `metadata.py`, `tiktok.py` e suíte de testes editoriais).

## Self-Check: PASSED
- Todos os arquivos criados e modificados verificados em disco (`tests/test_cli.py`, `tests/test_phase17_fail_closed.py`, `src/viralpanel/tasks.py`, `src/viralpanel/cli.py`, `src/viralpanel/telegram/service.py`, `src/viralpanel/studio/voice.py`, `src/viralpanel/publishing/service.py`).
- Todos os 4 commits verificados no histórico da branch (`d7b2ea1`, `799713f`, `3d74f5b`, `67cb6c3`).

---
*Phase: 17-hardening-fail-closed-parada-controlada-e-alinhamento-editor*
*Completed: 2026-12-02*
