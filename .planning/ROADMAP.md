# Roadmap: ViralPanel

## Milestones

- 🏁 **v1.0 ViralPanel MVP** — Phases 1–7 (Completed 2026-11-05, archived to [.planning/milestones/v1.0-ROADMAP.md](file:///.planning/milestones/v1.0-ROADMAP.md))
- 🏁 **v1.1 ZUNTO! Visual Engine** — Phases 8–15 (Completed 2026-11-20, archived to [.planning/milestones/v1.1-ROADMAP.md](file:///.planning/milestones/v1.1-ROADMAP.md))
- 🚧 **v1.2 Real Autonomous Pipeline** — Phases 16–18 (In Progress, started 2026-12-01)

---

## Milestone v1.2 — Real Autonomous Pipeline

**Objetivo Central:** Comprovar e consolidar a execução real ponta a ponta do pipeline ZUNTO! (Discovery-to-Studio) em PostgreSQL 16 + Redis, com travas estritas fail-closed, alinhamento editorial ZUNTO!, zero mocks silenciosos e sem publicação social.

### Phase Overview

- [x] **Phase 16: Infraestrutura PostgreSQL 16, Redis e Integridade do Schema** — Provisionamento operacional dos serviços reais, aplicação de migrações até `002 (head)`, validação de zero drift e conectividade real com PostgreSQL e Redis. (completed 2026-12-02)
- [x] **Phase 17: Hardening Fail-Closed, Parada Controlada e Alinhamento Editorial ZUNTO!** — Eliminação de fallbacks silenciosos (`MockVoiceSynthesizer`, `MockPublisher`, `MockTelegramClient`), criação do modo de parada controlada após o `StudioService`, alinhamento editorial ZUNTO! (`gemini.py`, `metadata.py`, `tiktok.py`) e cobertura de testes unitários/contrato. (completed 2026-12-02)
- [x] **Phase 18: Execução Real Discovery-to-Studio e Validação Audiovisual** — Validação real de coleta/download TikTok, Whisper, Gemini/Groq e Edge-TTS, execução E2E real completa até o Studio com persistência no PostgreSQL (`2` assets do Scripting + `3` assets do Studio, `0` publicações) e aprovação técnica/humana do vídeo final. (completed 2026-12-02)

---

## Phase Details

### Phase 16: Infraestrutura PostgreSQL 16, Redis e Integridade do Schema
**Goal:** Garantir que PostgreSQL 16 e Redis estejam ativos e acessíveis no ambiente de execução, com o schema Alembic aplicado até `002 (head)` e sem divergências contra `Base.metadata`.  
**Depends on:** Milestone v1.1 concluído (`002_add_metadata_json_to_scripts.py` já existente e validada em CI).  
**Requirements:** INFRA-01, INFRA-02  
**Success Criteria:**
  1. Serviços `postgres` (`postgres:16-alpine`, porta `5432`) e `redis` (`redis:7-alpine`, porta `6379`) ativos e saudáveis via Docker Compose.
  2. `alembic current` retorna `002 (head)` no banco alvo e `compare_metadata()` contra `Base.metadata` retorna lista vazia (`[]`).
  3. Conexão SQLAlchemy de runtime (`SessionLocal`) e lock distribuído Redis (`IdempotencyManager`) operam com sucesso contra os serviços reais sem `sqlite://` nem `fakeredis`.

### Phase 17: Hardening Fail-Closed, Parada Controlada e Alinhamento Editorial ZUNTO!
**Goal:** Blindar o pipeline contra mascaramento por mocks quando `PIPELINE_MOCK_MODE=false`, garantir parada segura antes do Telegram/Publishing na primeira E2E e alinhar 100% os prompts e metadados editoriais à marca ZUNTO!.  
**Depends on:** Phase 16  
**Requirements:** REAL-03, REAL-04, GUARD-01, GUARD-02  
**Success Criteria:**
  1. Com `PIPELINE_MOCK_MODE=false`, `FallbackVoiceSynthesizer`, `PublishingService` e `build_default_services()` não instanciam silenciosamente `MockVoiceSynthesizer`, `MockPublisher` nem `MockTelegramClient`, falhando fechado quando necessário.
  2. Ponto de entrada explícito executa `discovery -> scripting -> production` (`StudioService`) e encerra antes de `supervision` (Telegram) e `publishing` (`PublishingService`), preservando `0` publicações.
  3. `PERSONA`/`PROMPT_TEMPLATE` (`gemini.py`), `MetadataGenerator.DEFAULT_HASHTAGS` (`metadata.py`) e fallbacks residuais de `TikTokDiscoveryScraper` (`tiktok.py`) refletem integralmente o nicho ZUNTO! (curiosidades, ciência, tecnologia, descobertas e mistérios).
  4. Suíte completa de testes unitários e de integração (`pytest`) aprovada, com testes comprovando explicitamente os caminhos de falha quando `PIPELINE_MOCK_MODE=false`: ausência de credenciais, falha do Edge-TTS (sem fallback para `MockVoiceSynthesizer`), bloqueio de mocks em modo real (`MockPublisher`, `MockTelegramClient`, `MockGeminiScriptWriter`) e garantia de que a execução controlada termina após o `StudioService` sem invocar Telegram ou `PublishingService`.

### Phase 18: Execução Real Discovery-to-Studio e Validação Audiovisual
**Goal:** Comprovar empiricamente o funcionamento integrado real de Discovery e Downloader no TikTok, Whisper, Gemini/Groq, Edge-TTS e Studio FFmpeg em um ciclo completo real com persistência PostgreSQL e validação técnica/humana.  
**Depends on:** Phase 16, Phase 17  
**Requirements:** REAL-01, REAL-02, E2E-01, E2E-02  
**Success Criteria:**
  1. Coleta automática real (`TikTokDiscoveryScraper(use_fallback=False)`) e download real (`MediaDownloader`) obtêm e processam candidato legítimo do TikTok sem vídeo manual substituto.
  2. Transcrição `WhisperTranscriber`, geração de roteiro via Gemini/Groq real e síntese neural `EdgeTTSVoiceSynthesizer` executam ponta a ponta sem nenhum `Mock*`.
  3. Banco PostgreSQL 16 persiste `PipelineRun`, `SourceVideo` (`score > 0.0`), `Script` (com `metadata_json`), os `2` registros `Asset` de entrada de `ScriptingService.process()` (`source_video`, `source_audio`) e os `3` registros `Asset` principais do contrato de `StudioService.produce()` (`audio`, `avatar`, `final_video`), com `0` registros em `publications`.
  4. `MediaQualityValidator.validate_rendered_video()` aprova o arquivo `final_reaction_9x16.mp4` (`is_valid == True`) e inspeção humana confirma a qualidade visual e editorial final.

---

## Completed Milestones

### Milestone v1.1 — ZUNTO! Visual Engine
*Completed 2026-11-20 — 11 phases (Phases 8–15), 17 plans, 27 requirements satisfied.*  
*Archived to [.planning/milestones/v1.1-ROADMAP.md](file:///.planning/milestones/v1.1-ROADMAP.md), [.planning/milestones/v1.1-REQUIREMENTS.md](file:///.planning/milestones/v1.1-REQUIREMENTS.md) and [.planning/milestones/v1.1-phases/](file:///.planning/milestones/v1.1-phases/).*

### Milestone v1.0 — ViralPanel MVP
*Completed 2026-11-05 — 7 phases (Phases 1–7), 22 requirements satisfied.*  
*Archived to [.planning/milestones/v1.0-ROADMAP.md](file:///.planning/milestones/v1.0-ROADMAP.md) and [.planning/milestones/v1.0-REQUIREMENTS.md](file:///.planning/milestones/v1.0-REQUIREMENTS.md).*

---

## Progress

| Phase | Milestone | Plans Complete | Status | Completed |
|---|---|---|---|---|
| 16. Infraestrutura PostgreSQL 16, Redis e Schema | v1.2 | 1/1 | Complete    | 2026-12-02 |
| 17. Hardening Fail-Closed, Parada e Editorial ZUNTO! | v1.2 | 2/2 | Complete    | 2026-12-02 |
| 18. Execução Real Discovery-to-Studio e Validação | v1.2 | 2/2 | Complete    | 2026-12-02 |
