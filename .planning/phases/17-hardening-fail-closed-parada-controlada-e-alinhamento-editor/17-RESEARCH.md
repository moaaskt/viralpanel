# Phase 17: Hardening Fail-Closed, Parada Controlada e Alinhamento Editorial ZUNTO! - Research

**Researched:** 2026-12-02
**Domain:** Python 3.12 / Celery / Pydantic Settings / Fail-Closed Service Wiring / Editorial Alignment
**Confidence:** HIGH

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **D-01:** Expor a parada controlada via parâmetro explícito `stop_after: str | None = None` (ex.: `"production"`) em `trigger_daily_pipeline()` e `_run_pipeline()`, acompanhado de novo subcomando na CLI (`viralpanel run-pipeline --stop-after production`).
- **D-02:** `build_default_services()` deve aceitar `stop_after: str | None = None` (ou `include_downstream: bool = True`) e **não** instanciar `SupervisionService` nem `PublishingService` (retornando `None` para ambos) quando `stop_after="production"`, permitindo rodar o fluxo Discovery-to-Studio com `PIPELINE_MOCK_MODE=false` sem exigir tokens de Telegram ou redes sociais no `.env`.
- **D-03:** Ao encerrar com sucesso após `StudioService.produce()` em modo `stop_after="production"`, registrar `PipelineRun.stage = "production"`, `PipelineRun.status = "success"` (preservando o padrão atual de `tasks.py` até a v1.3+) e `SourceVideo.status = "produced"`, com `0` registros em `publications`.
- **D-04:** Em `FallbackVoiceSynthesizer` (`src/viralpanel/studio/voice.py`), `MockVoiceSynthesizer` só pode ser adicionado à cadeia padrão quando `settings.pipeline_mock_mode` for `True`; quando `PIPELINE_MOCK_MODE=false`, falhas no Edge-TTS/XTTS devem propagar `RuntimeError` imediatamente sem fallback silencioso.
- **D-05:** Em `PublishingService._build_default_publishers()` (`src/viralpanel/publishing/service.py`), quando `PIPELINE_MOCK_MODE=false`: instanciar apenas as plataformas efetivamente configuradas em `PlatformCredentials` (sem preencher plataformas ausentes com `MockPublisher`) e levantar `RuntimeError`/`ValueError` se nenhuma plataforma estiver configurada.
- **D-06:** Quando `PIPELINE_MOCK_MODE=false` e `SupervisionService` for requisitado (isto é, fora do modo `stop_after="production"`), `build_default_services()` e `SupervisionService()` devem falhar fechado (`ValueError`/`RuntimeError`) se `TELEGRAM_BOT_TOKEN` estiver ausente ou `client=None`, proibindo instanciação silenciosa de `MockTelegramClient`.
- **D-07:** Atualizar `PERSONA` (compartilhada por `GeminiScriptWriter` e `GroqScriptWriter`) e `PROMPT_TEMPLATE` em `src/viralpanel/scripting/gemini.py` para o nicho ZUNTO! (`curiosidades, ciência, tecnologia, descobertas e mistérios`), preservando o tom direto/provocativo, a máxima `'Você não sabia. Agora sabe.'`, concordância masculina/neutra e estrutura de `GeneratedScriptSchema`.
- **D-08:** Em `src/viralpanel/publishing/metadata.py`, alinhar `MetadataGenerator.DEFAULT_HASHTAGS` (`curiosidades`, `ciencia`, `tecnologia`, `descobertas`, `misterios`), `PLATFORM_SPECIFIC_TAGS` (substituindo `motivacaodiaria` por tags aderentes como `curiosidadesbrasil` / `fatoscuriosos`), `title` fallback e CTAs de descrição ao nicho ZUNTO!.
- **D-09:** Em `src/viralpanel/discovery/tiktok.py`, sincronizar os fallbacks residuais de `TikTokDiscoveryScraper.discover_trending()` (`tags`, `seeds`, `queries`) com `DiscoverySettings()` (`src/viralpanel/discovery/scoring.py` / `config/scoring.yaml`).
- **D-10:** Atualizar asserções editoriais antigas na suíte existente (ex.: `tests/test_publishing_metadata.py`) para o nicho ZUNTO! e adicionar suíte dedicada comprovando explicitamente os caminhos de falha com `PIPELINE_MOCK_MODE=false`: ausência de credenciais (LLM, Telegram, Publishing), falha do Edge-TTS sem fallback para `MockVoiceSynthesizer`, bloqueio de mocks em modo real (`MockPublisher`, `MockTelegramClient`, `MockGeminiScriptWriter`) e garantia de que `stop_after="production"` encerra após `StudioService` sem invocar Telegram ou `PublishingService` (`0` publicações).

### the agent's Discretion
- Nomenclatura exata das exceções (`RuntimeError` vs `ValueError`) onde não especificado, desde que consistentes com os padrões existentes (`ValueError` para credenciais ausentes, `RuntimeError` para falhas de cadeia/execução).
- Organização dos novos testes em arquivos dedicados ou nos arquivos de teste existentes (`test_studio_voice.py`, `test_publishing_service.py`, `test_celery_tasks.py`, `test_cli.py`).

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope (itens `F-08`, `F-03`, `F-04`, `F-05` e publicação social já estão formalmente adiados para `v1.3+` em `.planning/REQUIREMENTS.md`).
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| REAL-03 | Roteirização real via `GeminiScriptWriter` / `GroqScriptWriter` com alinhamento integral à identidade editorial ZUNTO! (`curiosidades, ciência, tecnologia, descobertas e mistérios`) em `PERSONA`, `PROMPT_TEMPLATE` e `MetadataGenerator.DEFAULT_HASHTAGS`. | Atualização de `PERSONA` e `PROMPT_TEMPLATE` em `src/viralpanel/scripting/gemini.py:16-59`, `MetadataGenerator` em `src/viralpanel/publishing/metadata.py:13-76` e fallbacks de `TikTokDiscoveryScraper.discover_trending()` em `src/viralpanel/discovery/tiktok.py:381-396`. |
| REAL-04 | Síntese real de voz neural via `EdgeTTSVoiceSynthesizer` protegida por trava fail-closed em `FallbackVoiceSynthesizer` que proíbe `MockVoiceSynthesizer` quando `PIPELINE_MOCK_MODE=false`. | Condicionar `self.synthesizers.append(MockVoiceSynthesizer())` em `src/viralpanel/studio/voice.py:508-509` a `if settings.pipeline_mock_mode:`. |
| GUARD-01 | Modo de execução controlada com parada explícita ao término do estágio `production` (`StudioService`), sem invocar Telegram (`SupervisionService`) nem publicação (`PublishingService`). | Parâmetro `stop_after: str | None = None` em `build_default_services()`, `_run_pipeline()`, `trigger_daily_pipeline()` (`src/viralpanel/tasks.py`) e subcomando `run-pipeline --stop-after` em `src/viralpanel/cli.py`. |
| GUARD-02 | Travas fail-closed em `PublishingService._build_default_publishers()` e `build_default_services()` impedindo instanciação silenciosa de `MockPublisher` e `MockTelegramClient` quando `PIPELINE_MOCK_MODE=false`. | Remoção de fallbacks silenciosos para `MockPublisher` em `src/viralpanel/publishing/service.py:29-47` e para `MockTelegramClient` em `src/viralpanel/telegram/service.py:15-25` e `src/viralpanel/tasks.py:34-40`. |
</phase_requirements>

## Summary

A Phase 17 concentra-se em três frentes bem delimitadas sobre código Python já existente, sem introdução de novas dependências externas nem alterações de schema de banco: (1) blindagem fail-closed contra instanciação silenciosa de mocks quando `PIPELINE_MOCK_MODE=false`, (2) parada controlada explícita após `StudioService.produce()` (`stop_after="production"`) para viabilizar a primeira execução E2E real Discovery-to-Studio sem exigir credenciais de Telegram ou redes sociais, e (3) alinhamento integral de prompts, metadados e fallbacks de descoberta à identidade editorial ZUNTO! (`curiosidades, ciência, tecnologia, descobertas e mistérios`).

O padrão fail-closed já existe em `FallbackScriptWriter` (`src/viralpanel/scripting/gemini.py:327`), que só adiciona `MockGeminiScriptWriter` quando `settings.pipeline_mock_mode` é `True`. Replicar exatamente esse padrão em `FallbackVoiceSynthesizer`, `PublishingService._build_default_publishers()`, `SupervisionService.__init__()` e `build_default_services()` elimina os pontos de mascaramento por mock, mantendo intacta a injeção explícita de mocks nos testes unitários.

**Primary recommendation:** Replicar o padrão fail-closed de `FallbackScriptWriter` nos 3 serviços restantes, adicionar `stop_after="production"` em `tasks.py` e `cli.py`, e alinhar `gemini.py`, `metadata.py` e `tiktok.py` aos termos canônicos de `config/scoring.yaml`.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Parada controlada (`stop_after`) | Orquestrador (`tasks.py`) | CLI (`cli.py`) | `tasks.py` controla o ciclo de vida de `PipelineRun` e lazy-init dos serviços; `cli.py` apenas expõe o gatilho manual. |
| Trava fail-closed de voz | Studio (`studio/voice.py`) | — | `FallbackVoiceSynthesizer` decide a cadeia de síntese com base em `settings.pipeline_mock_mode`. |
| Trava fail-closed de publicação | Publishing (`publishing/service.py`) | — | `_build_default_publishers()` instancia apenas adaptadores reais configurados quando `pipeline_mock_mode=False`. |
| Trava fail-closed de supervisão | Telegram (`telegram/service.py`) | Orquestrador (`tasks.py`) | `build_default_services()` e `SupervisionService()` devem rejeitar `MockTelegramClient` implícito em modo real. |
| Alinhamento editorial ZUNTO! | Scripting / Metadata / Discovery | `config/scoring.yaml` | Prompts (`gemini.py`), hashtags/CTAs (`metadata.py`) e fallbacks (`tiktok.py`) consomem a identidade ZUNTO! definida em `branding.py` e `scoring.yaml`. |

## Standard Stack

Nenhuma nova biblioteca externa é necessária para esta fase. Todo o trabalho utiliza a stack já instalada no `.venv`:
- **Python 3.12** + **Pydantic / pydantic-settings** (`get_settings()`, `DiscoverySettings`) [VERIFIED: `.venv\Scripts\python.exe -m pytest --version` -> `pytest 9.2.0`]
- **SQLAlchemy** (`PipelineRun`, `SourceVideo`, `Asset`, `Publication`) [VERIFIED: `src/viralpanel/tasks.py`]
- **argparse** (`src/viralpanel/cli.py:68`) [VERIFIED: `src/viralpanel/cli.py:68`]
- **pytest 9.2.0** [VERIFIED: `.venv\Scripts\python.exe -m pytest --version`]

## Architecture Patterns

### Pattern 1: Fail-Closed Service Wiring (Padrão `FallbackScriptWriter`)
**What:** Mocks nunca são adicionados como fallback implícito quando `get_settings().pipeline_mock_mode` é `False`. Mocks só entram na cadeia padrão quando `pipeline_mock_mode=True` ou quando injetados explicitamente via construtor (ex.: `synthesizers=[MockVoiceSynthesizer()]`, `publishers={"tiktok": MockPublisher("tiktok")}`, `client=MockTelegramClient()`).
**When to use:** `FallbackVoiceSynthesizer.__init__()`, `PublishingService._build_default_publishers()`, `SupervisionService.__init__()`, `build_default_services()`.

### Pattern 2: Parada Controlada (`stop_after="production"`)
**What:** `build_default_services(mock=..., stop_after=...)` retorna `(discovery, scripting, studio, None, None)` quando `stop_after == "production"`. Em `_run_pipeline()`, após `studio_service.produce(...)`, o bloco existente `if supervision_service is None: return summary` (`src/viralpanel/tasks.py:186-187`) encerra o fluxo antes de `supervision` e `publishing`, preservando `PipelineRun.stage = "production"`, `PipelineRun.status = "success"` e `0` registros em `publications`.
**When to use:** Primeira execução E2E real Discovery-to-Studio (Phase 18) e testes de contrato da Phase 17.

### Anti-Patterns to Avoid
- **Instanciação silenciosa de mocks em modo real:** Nunca fazer `client or MockTelegramClient()` ou `else: pubs[p] = MockPublisher(p)` quando `pipeline_mock_mode=False`.
- **Quebrar injeção explícita em testes:** Testes unitários que passam `publishers={...}` ou `synthesizers=[MockVoiceSynthesizer()]` ou `client=MockTelegramClient()` explicitamente devem continuar funcionando normalmente.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Lista de hashtags/seeds/queries ZUNTO! | Listas hardcoded duplicadas em `tiktok.py` | `DiscoverySettings()` (`src/viralpanel/discovery/scoring.py`) | Mantém `config/scoring.yaml` como fonte única da verdade. |
| Nome da marca e slogan | Strings soltas | `BrandGuidelines` (`src/viralpanel/branding.py`) | Evita divergência de branding. |

## Common Pitfalls

### Pitfall 1: `PublishingService.__init__` com `publishers={}` vazio
**What goes wrong:** `self.publishers = publishers or self._build_default_publishers()` (`src/viralpanel/publishing/service.py:27`) avalia `{}` como falsy e chama `_build_default_publishers()`.
**How to avoid:** Manter `if publishers is not None:` ou garantir que `_build_default_publishers()` levante `ValueError`/`RuntimeError` quando `pipeline_mock_mode=False` e nenhuma plataforma estiver configurada.

### Pitfall 2: `MockDiscoveryScraper` vs `TikTokDiscoveryScraper`
**What goes wrong:** `MockDiscoveryScraper.discover_trending()` (`src/viralpanel/discovery/tiktok.py:49-56`) também possui `tags = hashtags or ["desenvolvimentopessoal", "motivacao", "disciplina"]`.
**How to avoid:** Atualizar apenas `TikTokDiscoveryScraper.discover_trending()` (ou ambos se apropriado) garantindo que `TikTokDiscoveryScraper` use `DiscoverySettings()` como fallback residual.

### Pitfall 3: Testes existentes com asserções editoriais antigas
**What goes wrong:** `tests/test_publishing_metadata.py` pode validar hashtags antigas (`desenvolvimentopessoal`, `motivacao`, `motivacaodiaria`).
**How to avoid:** Atualizar as asserções em `tests/test_publishing_metadata.py` junto com a alteração de `metadata.py` (D-10).

## Validation Architecture

> `workflow.nyquist_validation` está `true` em `.planning/config.json`.

### Test Framework
| Property | Value |
|----------|-------|
| Framework | `pytest 9.2.0` |
| Config file | `pyproject.toml` (seção pytest) |
| Quick run command | `.venv\Scripts\python.exe -m pytest tests/test_studio_voice.py tests/test_publishing_service.py tests/test_publishing_metadata.py tests/test_celery_tasks.py tests/test_cli.py -q` |
| Full suite command | `.venv\Scripts\python.exe -m pytest -q` |

### Phase Requirements → Test Map
| Req ID / Decision | Behavior | Test Type | Automated Command | File Exists? |
|-------------------|----------|-----------|-------------------|-------------|
| REAL-04 / D-04 | `FallbackVoiceSynthesizer` sem `MockVoiceSynthesizer` quando `PIPELINE_MOCK_MODE=false`; falha do Edge-TTS propaga `RuntimeError` | unit | `.venv\Scripts\python.exe -m pytest tests/test_studio_voice.py -q` | ✅ |
| GUARD-02 / D-05 | `PublishingService._build_default_publishers()` bloqueia `MockPublisher` quando `PIPELINE_MOCK_MODE=false` e falha se nenhuma plataforma configurada | unit | `.venv\Scripts\python.exe -m pytest tests/test_publishing_service.py -q` | ✅ |
| GUARD-02 / D-06 | `SupervisionService()` e `build_default_services()` falham fechado (`ValueError`) se `TELEGRAM_BOT_TOKEN` ausente ou `client=None` com `PIPELINE_MOCK_MODE=false` | unit | `.venv\Scripts\python.exe -m pytest tests/test_celery_tasks.py -q` | ✅ |
| GUARD-01 / D-01, D-02, D-03 | `build_default_services(stop_after="production")` retorna `None` para `SupervisionService` e `PublishingService`; `_run_pipeline` / `trigger_daily_pipeline` encerram em `stage="production"`, `status="success"`, `0` publicações | unit/integration | `.venv\Scripts\python.exe -m pytest tests/test_celery_tasks.py -q` | ✅ |
| GUARD-01 / D-01 | CLI `viralpanel run-pipeline --stop-after production` parseia e invoca `trigger_daily_pipeline(..., stop_after="production")` | unit | `.venv\Scripts\python.exe -m pytest tests/test_cli.py -q` | ❌ Wave 0 |
| REAL-03 / D-07, D-08, D-09 | `PERSONA`/`PROMPT_TEMPLATE`, `MetadataGenerator` e `TikTokDiscoveryScraper` alinhados a ZUNTO! (`curiosidades`, `ciencia`, `tecnologia`, `descobertas`, `misterios`) | unit | `.venv\Scripts\python.exe -m pytest tests/test_publishing_metadata.py tests/test_phase17_fail_closed.py -q` | ✅ / ❌ Wave 0 |
| GUARD-02 / D-10 | Bloqueio de `MockGeminiScriptWriter` quando `PIPELINE_MOCK_MODE=false` e ausência de credenciais LLM | unit | `.venv\Scripts\python.exe -m pytest tests/test_phase17_fail_closed.py -q` | ❌ Wave 0 |

### Sampling Rate
- **Per task commit:** `.venv\Scripts\python.exe -m pytest tests/test_studio_voice.py tests/test_publishing_service.py tests/test_publishing_metadata.py tests/test_celery_tasks.py -q`
- **Per wave merge:** `.venv\Scripts\python.exe -m pytest -q`
- **Phase gate:** Full suite green before `/gsd-verify-work`

### Wave 0 Gaps
- [ ] `tests/test_cli.py` — cobertura do subcomando `run-pipeline --stop-after production` (D-01)
- [ ] `tests/test_phase17_fail_closed.py` (ou expansão equivalente nos arquivos existentes) — matriz completa de falhas `PIPELINE_MOCK_MODE=false` (D-10)

## Security Domain

| ASVS Category | Applies | Standard Control |
|---------------|---------|------------------|
| V2 Authentication | yes | Falha fechada (`ValueError`) quando `TELEGRAM_BOT_TOKEN`, chaves LLM ou credenciais de publicação estiverem ausentes em `PIPELINE_MOCK_MODE=false`. |
| V5 Input Validation | yes | `argparse` valida escolhas de `--stop-after` (`["production"]`); `GeneratedScriptSchema` (Pydantic) valida estrutura do roteiro. |

## Sources

### Primary (HIGH confidence)
- `src/viralpanel/tasks.py` — `build_default_services`, `_run_pipeline`, `trigger_daily_pipeline`
- `src/viralpanel/cli.py` — `build_parser`
- `src/viralpanel/studio/voice.py` — `FallbackVoiceSynthesizer`
- `src/viralpanel/publishing/service.py` — `PublishingService._build_default_publishers`
- `src/viralpanel/telegram/service.py` — `SupervisionService`
- `src/viralpanel/scripting/gemini.py` — `PERSONA`, `PROMPT_TEMPLATE`, `FallbackScriptWriter`
- `src/viralpanel/publishing/metadata.py` — `MetadataGenerator`
- `src/viralpanel/discovery/tiktok.py` — `TikTokDiscoveryScraper.discover_trending`
- `config/scoring.yaml` — Configuração editorial canônica ZUNTO!

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — 100% código interno já existente e testado.
- Architecture: HIGH — padrão fail-closed já implementado em `FallbackScriptWriter` e `if supervision_service is None:` já presente em `_run_pipeline()`.
- Pitfalls: HIGH — pontos de toque mapeados linha a linha.

**Research date:** 2026-12-02
**Valid until:** 2027-01-01
