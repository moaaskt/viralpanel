# Phase 18: Execução Real Discovery-to-Studio e Validação Audiovisual - Research

**Researched:** 2026-12-02
**Domain:** Execução E2E Real Discovery-to-Studio (TikTok, Whisper, Gemini/Groq, Edge-TTS, FFmpeg, PostgreSQL 16, Redis)
**Confidence:** HIGH

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **D-01:** Incluir um checkpoint humano pré-execução (`checkpoint:human-action`) no plano da Phase 18 para o usuário configurar `GEMINI_API_KEY` e/ou `GROQ_API_KEY` (e opcionalmente `TIKTOK_COOKIES_PATH` caso o TikTok exija sessão) no `.env` antes da execução real do pipeline.
- **D-02:** Executar o fluxo oficial via CLI `viralpanel run-pipeline --stop-after production` com `PIPELINE_MOCK_MODE=false` contra PostgreSQL 16 + Redis reais, usando coleta automática do `TikTokDiscoveryScraper(use_fallback=False)` (sem vídeo manual substituto) e preservando o contrato da Phase 08 (`PipelineRun`, `SourceVideo` com `score > 0.0`, `Script` com `metadata_json`, `2` `Asset`s de `ScriptingService.process()` + `3` `Asset`s de `StudioService.produce()`, e `0` registros em `publications`).
- **D-03:** Validar tecnicamente o arquivo `final_reaction_9x16.mp4` com `MediaQualityValidator.validate_rendered_video() == True` e encerrar com um checkpoint `human-verify` apresentando o caminho do vídeo, métricas do `MediaQualityValidator` e contagem persistida no PostgreSQL (`2 + 3` `Asset`s, `0` `publications`) para aprovação visual humana.

### the agent's Discretion
- Tratamento de limpeza/reexecução caso o `IdempotencyManager` no Redis já possua lock para a `run_date` corrente durante testes repetidos.

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| REAL-01 | Descoberta e download automáticos reais no TikTok (`TikTokDiscoveryScraper(use_fallback=False)` + `MediaDownloader`), aderentes a `config/scoring.yaml`, sem uso de vídeos manuais substitutos | `src/viralpanel/discovery/tiktok.py`, `src/viralpanel/media/downloader.py`, `config/scoring.yaml` verificados |
| REAL-02 | Transcrição real de fala em português via `WhisperTranscriber` (`faster-whisper`) sobre áudio extraído do TikTok, aplicando o portão mínimo de fala e limpeza atômica de mídia órfã em `InsufficientSpeechError` | `src/viralpanel/media/transcriber.py`, `src/viralpanel/scripting/service.py` (`MIN_SPEECH_WORDS = 15`) verificados |
| E2E-01 | Execução ponta a ponta real completa Discovery-to-Studio persistida no PostgreSQL 16 com `PIPELINE_MOCK_MODE=false`, preservando estritamente os contratos existentes (`PipelineRun`, `SourceVideo` `score > 0.0`, `Script` com `metadata_json`, `2` + `3` `Asset`s, `0` `publications`) | `src/viralpanel/cli.py`, `src/viralpanel/tasks.py`, `src/viralpanel/studio/service.py` verificados |
| E2E-02 | Validação técnica automatizada (`MediaQualityValidator.validate_rendered_video() == True`) e inspeção visual humana aprovando o arquivo real `final_reaction_9x16.mp4` produzido | `src/viralpanel/studio/validator.py` e checkpoint `human-verify` verificados |
</phase_requirements>

## Summary

A Phase 18 é uma fase de **comprovação empírica e validação E2E** do pipeline real Discovery-to-Studio já construído e endurecido nas Phases 16 e 17. Não há novos pacotes a instalar nem alterações arquiteturais de grande porte: todos os componentes (`TikTokDiscoveryScraper(use_fallback=False)`, `MediaDownloader`, `WhisperTranscriber`, `FallbackScriptWriter`, `FallbackVoiceSynthesizer`, `AudioReactiveAvatarAnimator`, `StudioService.produce()`, `MediaQualityValidator.validate_rendered_video()`) já estão implementados e conectados em `build_default_services()` (`src/viralpanel/tasks.py:29-106`) e expostos via CLI (`viralpanel run-pipeline --stop-after production` em `src/viralpanel/cli.py:68-77`).

Os principais pontos de atenção operacional para o planejamento são:
1. **Pré-requisitos de ambiente e credenciais:** O Docker Desktop precisa estar ativo (`docker compose up -d` para PostgreSQL 16 + Redis) e o usuário precisa configurar `GEMINI_API_KEY` e/ou `GROQ_API_KEY` (e opcionalmente `TIKTOK_COOKIES_PATH`) no `.env` via `checkpoint:human-action` antes da execução real.
2. **Idempotência no Redis (`IdempotencyManager`):** Em reexecuções no mesmo dia (`run_date`), o lock distribuído no Redis pode impedir nova execução se não for limpo ou se `run_date` não for tratado. O plano deve prever a limpeza controlada da chave de lock da `run_date` em caso de retry durante a validação.
3. **Portão de fala (`MIN_SPEECH_WORDS = 15`):** Vídeos do TikTok sem fala suficiente levantam `InsufficientSpeechError` (`src/viralpanel/scripting/service.py:14-55`), marcam `source.status = "skipped_no_speech"` e removem `source.mp4` e `audio.wav` do disco, permitindo que o loop de candidatos tente o próximo vídeo ranqueado.

**Primary recommendation:** Estruturar o plano em: (1) verificação de infraestrutura Docker (PostgreSQL 16 + Redis) + `checkpoint:human-action` para `.env`, (2) execução real via `viralpanel run-pipeline --stop-after production` com `PIPELINE_MOCK_MODE=false` e verificação de contratos no PostgreSQL, e (3) validação técnica via `MediaQualityValidator.validate_rendered_video()` + `checkpoint:human-verify` para inspeção visual humana do `final_reaction_9x16.mp4`.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Discovery & Download TikTok | API / Backend (`TikTokDiscoveryScraper`, `MediaDownloader`) | — | Coleta via Patchright/yt-dlp e extração de áudio FFmpeg ocorrem no worker/CLI |
| Transcrição & Roteirização | API / Backend (`WhisperTranscriber`, `ScriptingService`) | — | Portão pós-Whisper (`MIN_SPEECH_WORDS = 15`) e chamada LLM (`GeminiScriptWriter`/`GroqScriptWriter`) |
| Síntese, Avatar & Render 9:16 | API / Backend (`StudioService`, `ReactionVideoRenderer`) | — | Edge-TTS, animação de avatar e composição FFmpeg 9:16 |
| Persistência & Idempotência | Database / Storage (PostgreSQL 16, Redis, `StorageManager`) | — | `PipelineRun`, `SourceVideo`, `Script`, `Asset`s e lock distribuído `IdempotencyManager` |
| Validação Técnica & Visual | API / Backend (`MediaQualityValidator`) | Humano (`checkpoint:human-verify`) | Validação FFprobe/pixels automatizada + inspeção visual humana do MP4 final |

## Standard Stack

Nenhum pacote externo novo é necessário nesta fase. A stack já está instalada em `.venv` e configurada em `docker-compose.yml`:
- **Runtime:** Python (`.venv\Scripts\python.exe`), FFmpeg / FFprobe `9.0.2` (verificado no PATH) `[VERIFIED: ffmpeg -version / ffprobe -version]`
- **Infraestrutura:** PostgreSQL 16 + Redis via Docker Compose (`docker-compose.yml`) `[VERIFIED: REQUIREMENTS.md:14]`
- **Pipeline:** `TikTokDiscoveryScraper(use_fallback=False)`, `MediaDownloader` (`yt-dlp`), `WhisperTranscriber` (`faster-whisper`), `FallbackScriptWriter` (Gemini/Groq), `FallbackVoiceSynthesizer` (`edge-tts`), `StudioService` + `MediaQualityValidator` `[VERIFIED: src/viralpanel/tasks.py:75-86]`

## Architecture Patterns

### Fluxo Oficial de Execução Real (`--stop-after production`)
1. `viralpanel run-pipeline --stop-after production` (`src/viralpanel/cli.py:68-77`) chama `trigger_daily_pipeline(stop_after="production")`.
2. `build_default_services(stop_after="production")` (`src/viralpanel/tasks.py:29-86`) instancia `DiscoveryService(TikTokDiscoveryScraper(use_fallback=False))`, `ScriptingService(MediaDownloader(), WhisperTranscriber(...), FallbackScriptWriter())`, `StudioService(FallbackVoiceSynthesizer(), AudioReactiveAvatarAnimator())`, retornando `None` para `SupervisionService` e `PublishingService`.
3. `ScriptingService.process()` (`src/viralpanel/scripting/service.py:33-91`) baixa `source.mp4`, extrai `audio.wav`, transcreve com Whisper, valida `word_count >= 15`, gera roteiro e persiste `Script` + `2` `Asset`s (`source_video`, `source_audio`).
4. `StudioService.produce()` (`src/viralpanel/studio/service.py:77-170`) gera `narration.wav` (`audio`), `avatar.mp4` (`avatar`) e `final_reaction_9x16.mp4` (`final_video`) — totalizando `3` `Asset`s adicionais.

### Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Orquestração do pipeline | Script ad-hoc chamando serviços | `viralpanel run-pipeline --stop-after production` | Garante uso de `IdempotencyManager`, `PipelineRun`, transações e travas fail-closed |
| Validação de vídeo 9:16 | Checagem manual de `ffprobe` | `MediaQualityValidator.validate_rendered_video()` | Verifica resolução, FPS, codecs, áudio, duração e integridade do stream |

## Common Pitfalls

### Pitfall 1: Docker Desktop desligado ou containers parados
**What goes wrong:** `docker compose ps` falha com `failed to connect to the docker API` quando o Docker Desktop não está rodando.
**How to avoid:** Verificar `docker compose ps` no início da execução; se necessário, iniciar Docker Desktop / `docker compose up -d` e validar conectividade com PostgreSQL 16 e Redis antes de rodar o pipeline.

### Pitfall 2: Lock residual no `IdempotencyManager` (Redis)
**What goes wrong:** Reexecutar `viralpanel run-pipeline` na mesma `run_date` retorna `{"status": "skipped"}` porque o lock Redis já existe.
**How to avoid:** Caso uma execução anterior no mesmo dia tenha falhado ou precise ser repetida, limpar a chave de lock correspondente no Redis antes da nova tentativa.

### Pitfall 3: Chaves de API ausentes ou bloqueio do TikTok
**What goes wrong:** Sem `GEMINI_API_KEY`/`GROQ_API_KEY` no `.env`, `FallbackScriptWriter` falha. Se o TikTok bloquear requisições anônimas, `TikTokDiscoveryScraper` pode retornar lista vazia ou `yt-dlp` falhar.
**How to avoid:** `checkpoint:human-action` pré-execução para configurar `.env` (incluindo `TIKTOK_COOKIES_PATH` se necessário). Nunca expor valores de `.env` em logs ou relatórios.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python (`.venv`) | Execução CLI & testes | ✓ | `.venv\Scripts\python.exe` | — |
| FFmpeg / FFprobe | Extração de áudio, render 9:16, validação | ✓ | `9.0.2-full_build` | — |
| Docker Desktop | PostgreSQL 16 + Redis | ✗ (daemon parado no momento da checagem) | — | Iniciar Docker Desktop + `docker compose up -d` |

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | `pytest` (via `.venv\Scripts\python.exe -m pytest`) |
| Quick run command | `.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_studio_validator.py` |
| Full suite command | `.venv\Scripts\python.exe -m pytest -q --tb=short` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| REAL-01 | Discovery + Download real TikTok (`use_fallback=False`) | E2E real | `.venv\Scripts\python.exe -m viralpanel.cli run-pipeline --stop-after production` | ✅ |
| REAL-02 | Transcrição Whisper + portão `MIN_SPEECH_WORDS = 15` | E2E real | Mesma execução E2E + checagem DB/disco | ✅ |
| E2E-01 | Contrato PostgreSQL (`PipelineRun`, `SourceVideo`, `Script`, `2+3` `Asset`s, `0` `publications`) | Integration / DB query | Query SQLAlchemy/psql pós-execução | ✅ |
| E2E-02 | `MediaQualityValidator.validate_rendered_video() == True` + inspeção visual humana | Automated + `human-verify` | Script Python chamando `MediaQualityValidator` + checkpoint humano | ✅ |

### Wave 0 Gaps
None — existing test infrastructure and CLI entrypoints cover all phase requirements.

## Security Domain

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2/V3/V4/V6 | no | Fase de execução CLI local sem novos endpoints |
| V5 Input Validation | yes | `MediaQualityValidator` e `SafeZones9x16` validam mídia; segredos `.env` nunca são logados |

## Sources

### Primary (HIGH confidence)
- `src/viralpanel/discovery/tiktok.py` — `TikTokDiscoveryScraper(use_fallback=False)`
- `src/viralpanel/media/downloader.py` — `MediaDownloader.download_video()` e `extract_audio()`
- `src/viralpanel/media/transcriber.py` — `WhisperTranscriber`
- `src/viralpanel/scripting/service.py` — `MIN_SPEECH_WORDS = 15`, `InsufficientSpeechError`, criação dos `2` `Asset`s
- `src/viralpanel/studio/service.py` — `StudioService.produce()`, criação dos `3` `Asset`s
- `src/viralpanel/studio/validator.py` — `MediaQualityValidator.validate_rendered_video()`
- `src/viralpanel/cli.py` e `src/viralpanel/tasks.py` — `run-pipeline --stop-after production`

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — todos os módulos e binários verificados no repositório e ambiente local
- Architecture: HIGH — fluxo completo lido diretamente nos arquivos-fonte
- Pitfalls: HIGH — Docker daemon parado observado empiricamente; lock Redis e portão Whisper verificados no código

**Research date:** 2026-12-02
**Valid until:** 2026-12-09 (7 dias — fase de execução operacional)

---

## Gap Closure Research: SourceVisualQualityGate

**Researched:** 2026-12-02
**Scope:** Triagem visual de fontes (`D-04` a `D-08` em `18-CONTEXT.md`) pós-reprovação `human-verify`.

### 1. Stack de OCR Local no `.venv` (Python 3.14.7 Windows x64)

Verificação somente leitura executada no `.venv`:
- **Python:** `3.14.7` (MSC v.1944 64 bit AMD64) `[VERIFIED: .venv/Scripts/python.exe]`
- **Já instalados no `.venv`:** `onnxruntime==1.32.0`, `numpy==2.5.4` `[VERIFIED: importlib.metadata]`
- **Não instalados:** `rapidocr-onnxruntime`, `pytesseract`, `easyocr`, `opencv-python`, `pillow` `[VERIFIED: importlib.metadata]`
- **Binário `tesseract` no sistema:** ausente no PATH `[VERIFIED: Get-Command tesseract]`
- **FFmpeg no sistema:** `ffmpeg 9.0.2-full_build-www.gyan.dev` disponível no PATH `[VERIFIED: ffmpeg -version]`

**Recomendação:** Usar `rapidocr-onnxruntime` (ou `rapidocr`) `[ASSUMED]` pois aproveita `onnxruntime==1.32.0` já instalado sem exigir binário externo do Tesseract nem PyTorch (`easyocr`). Definir uma interface/protocolo `OcrEngine` injetável em `SourceVisualQualityGate` para manter testabilidade 100% desacoplada.

### 2. Amostragem de Frames (FFmpeg) e Heurística de Classificação

**Comando FFmpeg recomendado** (executado em `tempfile.TemporaryDirectory` com limpeza automática):
```bash
ffmpeg -y -i <source.mp4> -vf "fps=1" -frames:v 12 <tmp_dir>/frame_%03d.jpg
```

**Diferenciação configurável (`VisualQualityConfig`)** — nunca rejeitar apenas por haver texto em algum frame (`D-05`):
1. **Filtro de confiança:** ignorar detecções com `confidence < min_confidence` (padrão `0.60`).
2. **Legendas embutidas (`skipped_hard_subs`):** texto na zona inferior/central (`y_center` entre `0.65` e `0.95`, `x_center` entre `0.15` e `0.85`) presente em `>= subtitle_frame_ratio` (padrão `0.40` dos frames amostrados).
3. **Marca d'água persistente (`skipped_watermark`):** texto contendo `@` ou posicionado em zonas de canto/borda (`x < 0.25` ou `x > 0.75` ou `y < 0.20` ou `y > 0.80`) com conteúdo normalizado repetido na mesma região em `>= watermark_frame_ratio` (padrão `0.50` dos frames).
4. **Texto incidental de cena (aprovado):** texto fora das zonas críticas ou com baixa persistência temporal (`< 0.35` dos frames) é ignorado e o vídeo é aprovado.

### 3. Impacto em `SourceVideo`, Limpeza Atômica e Loop em `tasks.py`

- **Sem migração Alembic (`F-08` / Migration `003` adiada):**
  - `SourceVideo.status` é `String(32)` `[VERIFIED: src/viralpanel/models.py:28]`: aceita `"skipped_hard_subs"` (17 chars) e `"skipped_watermark"` (17 chars) diretamente.
  - `SourceVideo.metrics` é `JSON` `[VERIFIED: src/viralpanel/models.py:25]`: preservar o dicionário original de discovery e anexar a chave `"visual_quality_gate"` com `reason`, `frames_sampled`, `details` e `checked_at`.
- **`ScriptingService.process()` (`src/viralpanel/scripting/service.py`):**
  - Executar `SourceVisualQualityGate.evaluate(video)` logo após `self.downloader.fetch(run_id, source.url)` (antes do Whisper para evitar custo de transcrição em vídeos reprovados).
  - Em rejeição: atualizar `source.status` e `source.metrics`, fazer `db.commit()`, remover atomicamente `video.unlink(missing_ok=True)` e `audio.unlink(missing_ok=True)` (mesmo padrão de `InsufficientSpeechError` nas linhas 44-55), e levantar `SourceVisualQualityError(RuntimeError)`.
- **`_run_pipeline()` (`src/viralpanel/tasks.py`):**
  - Capturar `SourceVisualQualityError` no loop `for attempt in range(1, max_candidate_attempts + 1):` (linhas 156-183), registrar `selected_candidate.url` em `skipped_urls` e avançar via `discovery_service.select_best_candidate(db=db)`.

### 4. Estratégia de Testes

- **Unitários:** `OcrEngine` e extrator de frames mockados cobrindo: (a) aprovação com texto incidental, (b) rejeição por `hard_subs`, (c) rejeição por `watermark` (`@usuario`/canto), (d) limpeza atômica de `source.mp4` + `audio.wav` e atualização de `SourceVideo.status`/`metrics`, (e) avanço para o próximo candidato no loop de `tasks.py`.
- **Integração:** extração real de frames com `ffmpeg` sobre vídeo sintético gerado em `tmp_path` validando que `frame_%03d.jpg` é criado e limpo corretamente.

