# Phase 17: Hardening Fail-Closed, Parada Controlada e Alinhamento Editorial ZUNTO! - Context

**Gathered:** 2026-12-02
**Status:** Ready for planning

<domain>
## Phase Boundary

Blindar o pipeline contra mascaramento por mocks quando `PIPELINE_MOCK_MODE=false`, garantir parada segura e explícita após o `StudioService.produce()` (antes de `SupervisionService`/Telegram e `PublishingService`) na primeira E2E, alinhar 100% os prompts e metadados editoriais à marca ZUNTO! (`curiosidades, ciência, tecnologia, descobertas e mistérios`) e cobrir os caminhos de falha e bloqueio de mocks com testes unitários e de contrato.

</domain>

<decisions>
## Implementation Decisions

### Parada Controlada & Lazy-Init (GUARD-01 / GUARD-02)
- **D-01:** Expor a parada controlada via parâmetro explícito `stop_after: str | None = None` (ex.: `"production"`) em `trigger_daily_pipeline()` e `_run_pipeline()`, acompanhado de novo subcomando na CLI (`viralpanel run-pipeline --stop-after production`).
- **D-02:** `build_default_services()` deve aceitar `stop_after: str | None = None` (ou `include_downstream: bool = True`) e **não** instanciar `SupervisionService` nem `PublishingService` (retornando `None` para ambos) quando `stop_after="production"`, permitindo rodar o fluxo Discovery-to-Studio com `PIPELINE_MOCK_MODE=false` sem exigir tokens de Telegram ou redes sociais no `.env`.
- **D-03:** Ao encerrar com sucesso após `StudioService.produce()` em modo `stop_after="production"`, registrar `PipelineRun.stage = "production"`, `PipelineRun.status = "success"` (preservando o padrão atual de `tasks.py` até a v1.3+) e `SourceVideo.status = "produced"`, com `0` registros em `publications`.

### Política Fail-Closed de Voz, Mocks e Serviços (REAL-04 / GUARD-02)
- **D-04:** Em `FallbackVoiceSynthesizer` (`src/viralpanel/studio/voice.py`), `MockVoiceSynthesizer` só pode ser adicionado à cadeia padrão quando `settings.pipeline_mock_mode` for `True`; quando `PIPELINE_MOCK_MODE=false`, falhas no Edge-TTS/XTTS devem propagar `RuntimeError` imediatamente sem fallback silencioso.
- **D-05:** Em `PublishingService._build_default_publishers()` (`src/viralpanel/publishing/service.py`), quando `PIPELINE_MOCK_MODE=false`: instanciar apenas as plataformas efetivamente configuradas em `PlatformCredentials` (sem preencher plataformas ausentes com `MockPublisher`) e levantar `RuntimeError`/`ValueError` se nenhuma plataforma estiver configurada.
- **D-06:** Quando `PIPELINE_MOCK_MODE=false` e `SupervisionService` for requisitado (isto é, fora do modo `stop_after="production"`), `build_default_services()` e `SupervisionService()` devem falhar fechado (`ValueError`/`RuntimeError`) se `TELEGRAM_BOT_TOKEN` estiver ausente ou `client=None`, proibindo instanciação silenciosa de `MockTelegramClient`.

### Alinhamento Editorial ZUNTO! (REAL-03)
- **D-07:** Atualizar `PERSONA` (compartilhada por `GeminiScriptWriter` e `GroqScriptWriter`) e `PROMPT_TEMPLATE` em `src/viralpanel/scripting/gemini.py` para o nicho ZUNTO! (`curiosidades, ciência, tecnologia, descobertas e mistérios`), preservando o tom direto/provocativo, a máxima `'Você não sabia. Agora sabe.'`, concordância masculina/neutra e estrutura de `GeneratedScriptSchema`.
- **D-08:** Em `src/viralpanel/publishing/metadata.py`, alinhar `MetadataGenerator.DEFAULT_HASHTAGS` (`curiosidades`, `ciencia`, `tecnologia`, `descobertas`, `misterios`), `PLATFORM_SPECIFIC_TAGS` (substituindo `motivacaodiaria` por tags aderentes como `curiosidadesbrasil` / `fatoscuriosos`), `title` fallback e CTAs de descrição ao nicho ZUNTO!.
- **D-09:** Em `src/viralpanel/discovery/tiktok.py`, sincronizar os fallbacks residuais de `TikTokDiscoveryScraper.discover_trending()` (`tags`, `seeds`, `queries`) com `DiscoverySettings()` (`src/viralpanel/discovery/scoring.py` / `config/scoring.yaml`).

### Matriz de Testes de Falha & Contratos (GUARD-01 / GUARD-02 / REAL-03 / REAL-04)
- **D-10:** Atualizar asserções editoriais antigas na suíte existente (ex.: `tests/test_publishing_metadata.py`) para o nicho ZUNTO! e adicionar suíte dedicada comprovando explicitamente os caminhos de falha com `PIPELINE_MOCK_MODE=false`: ausência de credenciais (LLM, Telegram, Publishing), falha do Edge-TTS sem fallback para `MockVoiceSynthesizer`, bloqueio de mocks em modo real (`MockPublisher`, `MockTelegramClient`, `MockGeminiScriptWriter`) e garantia de que `stop_after="production"` encerra após `StudioService` sem invocar Telegram ou `PublishingService` (`0` publicações).

### the agent's Discretion
- Nomenclatura exata das exceções (`RuntimeError` vs `ValueError`) onde não especificado, desde que consistentes com os padrões existentes (`ValueError` para credenciais ausentes, `RuntimeError` para falhas de cadeia/execução).
- Organização dos novos testes em arquivos dedicados ou nos arquivos de teste existentes (`test_studio_voice.py`, `test_publishing_service.py`, `test_celery_tasks.py`, `test_cli.py`).

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Milestone & Requirements
- `.planning/ROADMAP.md` — Goal, Requirements (`REAL-03`, `REAL-04`, `GUARD-01`, `GUARD-02`) e Success Criteria da Phase 17
- `.planning/REQUIREMENTS.md` — Definições formais dos requisitos v1.2 e itens adiados para v1.3+ (`F-08`, `F-03`, `F-04`, `F-05`)
- `.planning/PROJECT.md` — Identidade editorial ZUNTO!, constraints e contrato de `Asset`s preservado da Phase 08
- `config/scoring.yaml` — Fonte canônica de hashtags, seed accounts e search queries do nicho ZUNTO!

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `src/viralpanel/discovery/scoring.py` (`DiscoverySettings`): Já define `hashtags`, `seed_accounts` e `search_queries` alinhados ao nicho ZUNTO!, podendo servir de referência direta para os fallbacks de `TikTokDiscoveryScraper`.
- `src/viralpanel/branding.py` (`BrandGuidelines`): Centraliza `BRAND_NAME = "ZUNTO!"` e `SLOGAN = "Você não sabia. Agora sabe."`.
- `src/viralpanel/tasks.py` (`_run_pipeline`): Já possui `if supervision_service is None: return summary` após `studio_service.produce(...)`, facilitando a integração limpa de `stop_after="production"`.

### Established Patterns
- `FallbackScriptWriter` (`src/viralpanel/scripting/gemini.py`): Já implementa padrão fail-closed verificando `settings.pipeline_mock_mode` antes de adicionar `MockGeminiScriptWriter` — padrão a ser replicado em `FallbackVoiceSynthesizer`, `PublishingService` e `SupervisionService`.
- `GeminiScriptWriter` e `TelegramClient`: Levantam `ValueError` quando faltam chaves/tokens obrigatórios.

### Integration Points
- `src/viralpanel/tasks.py`: `build_default_services()`, `_run_pipeline()` e `trigger_daily_pipeline()`
- `src/viralpanel/cli.py`: `build_parser()` para adicionar o subcomando `run-pipeline` com `--stop-after`
- `src/viralpanel/studio/voice.py`: `FallbackVoiceSynthesizer.__init__()`
- `src/viralpanel/publishing/service.py`: `PublishingService._build_default_publishers()`
- `src/viralpanel/telegram/service.py`: `SupervisionService.__init__()`
- `src/viralpanel/scripting/gemini.py`, `src/viralpanel/publishing/metadata.py`, `src/viralpanel/discovery/tiktok.py`

</code_context>

<specifics>
## Specific Ideas

- Preservar integralmente o contrato da Phase 08: `StudioService.produce()` persiste 3 `Asset`s (`audio`, `avatar`, `final_video`) além dos 2 `Asset`s de entrada de `ScriptingService.process()` (`source_video`, `source_audio`).
- Garantir que testes unitários existentes que usam `mock=True` ou injetam `MockVoiceSynthesizer` / `MockPublisher` explicitamente continuem funcionando sem quebrar a suíte.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope (itens `F-08`, `F-03`, `F-04`, `F-05` e publicação social já estão formalmente adiados para `v1.3+` em `.planning/REQUIREMENTS.md`).

</deferred>

---

*Phase: 17-Hardening Fail-Closed, Parada Controlada e Alinhamento Editorial ZUNTO!*
*Context gathered: 2026-12-02*
