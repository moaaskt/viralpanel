# Requirements: Milestone v1.2 — Real Autonomous Pipeline

**Defined:** 2026-12-01  
**Core Value:** Automatizar 100% do ciclo de descoberta, produção e publicação de vídeos curtos de alta qualidade com consistência diária, comprovando na v1.2 a execução real Discovery-to-Studio sem mocks silenciosos.

---

## v1.2 Requirements

Requisitos ativos para comprovação e consolidação do pipeline real Discovery-to-Studio (sem publicação social).

### Infraestrutura & Schema (INFRA)

- [x] **INFRA-01**: PostgreSQL 16 e Redis operacionais localmente via Docker Compose (`docker-compose.yml`), com migrações Alembic aplicadas até `002 (head)` e zero schema drift verificado via `compare_metadata()` contra `Base.metadata`.
- [x] **INFRA-02**: Orquestrador do pipeline operando contra sessão real PostgreSQL 16 e lock distribuído real Redis (`IdempotencyManager`), sem substituição por `sqlite://` ou `fakeredis`.

### Integrações Reais & Alinhamento Editorial ZUNTO! (REAL)

- [x] **REAL-01**: Descoberta e download automáticos reais no TikTok (`TikTokDiscoveryScraper(use_fallback=False)` + `MediaDownloader`), aderentes a `config/scoring.yaml`, sem uso de vídeos manuais substitutos e com fallback default residual em `tiktok.py` alinhado a `DiscoverySettings`.
- [x] **REAL-02**: Transcrição real de fala em português via `WhisperTranscriber` (`faster-whisper`) sobre áudio extraído do TikTok, aplicando o portão mínimo de fala e limpeza atômica de mídia órfã em `InsufficientSpeechError`.
- [x] **REAL-03**: Roteirização real via `GeminiScriptWriter` / `GroqScriptWriter` com alinhamento integral à identidade editorial ZUNTO! (curiosidades, ciência, tecnologia, descobertas e mistérios) em `PERSONA` e `PROMPT_TEMPLATE` (`src/viralpanel/scripting/gemini.py`) e `MetadataGenerator.DEFAULT_HASHTAGS` (`src/viralpanel/publishing/metadata.py`).
- [x] **REAL-04**: Síntese real de voz neural via `EdgeTTSVoiceSynthesizer` (com sidecar `WordBoundary`) protegida por trava fail-closed em `FallbackVoiceSynthesizer` que proíbe instanciação de `MockVoiceSynthesizer` quando `PIPELINE_MOCK_MODE=false`.

### Fronteiras de Segurança & Controle (GUARD)

- [x] **GUARD-01**: Modo de execução controlada com parada explícita ao término do estágio `production` (`StudioService`), sem invocar Telegram (`SupervisionService`) nem publicação (`PublishingService`).
- [x] **GUARD-02**: Travas fail-closed em `PublishingService._build_default_publishers()` e `build_default_services()` impedindo instanciação silenciosa de `MockPublisher` e `MockTelegramClient` quando `PIPELINE_MOCK_MODE=false`.

### Execução E2E Real & Validação (E2E)

- [x] **E2E-01**: Execução ponta a ponta real completa Discovery-to-Studio persistida no PostgreSQL 16 com `PIPELINE_MOCK_MODE=false`, preservando estritamente os contratos existentes: `PipelineRun`, `SourceVideo` descoberto automaticamente (`score > 0.0`), `Script` (com `metadata_json`), os `2` registros `Asset` de entrada criados por `ScriptingService.process()` (`source_video`, `source_audio`), os `3` registros `Asset` principais do contrato da Phase 08 criados por `StudioService.produce()` (`audio`, `avatar`, `final_video`), e `0` registros em `publications`.
- [x] **E2E-02**: Validação técnica automatizada (`MediaQualityValidator.validate_rendered_video() == True`) e inspeção visual humana aprovando o arquivo real `final_reaction_9x16.mp4` produzido.

---

## Future Requirements (v1.3+)

Itens adiados deliberadamente do `v1.2` e registrados para avaliação em milestones futuros:

### Ciclo de Vida de Assets & Banco (v1.3+)
- **F-08 / Asset Lifecycle**: Adição da coluna `Asset.status` e migração Alembic `003_add_status_to_assets.py` para rastreio de expiração/purga (`"purged"`) em `StorageManager.cleanup_old_runs()`.

### Concorrência, Recuperação & API (v1.3+)
- **F-03 / Status Canônico**: Padronização de `PipelineRun.status` entre `tasks.py` (`"success"`) e `api/routes.py` (`"completed"`).
- **F-04 / Concorrência Multi-Worker**: Seleção atômica via `SELECT ... FOR UPDATE SKIP LOCKED`, leases configuráveis e fencing tokens (`reservation_token`).
- **F-05 / Retry Recovery**: Retomada de candidatos em estágio intermediário (`analyzing`/`scripted`) vinculados ao `run_id` em retries do Celery.
- **F-09 / F-11 / F-13**: Exposição de `metadata_json` no `ScriptSchema` da API REST, rollbacks explícitos adicionais e remoção de dead code residual em `SupervisionService`.

### Ecossistema Social & Supervisão ao Vivo (v1.3+)
- **F-02 / Publicação Social Oficial**: Upload binário em chunks (TikTok Content Posting API v2), resumable upload (Meta Graph API v21.0), OAuth 2.0 token refresh + stream multipart (YouTube Data API v3), aprovação granular por plataforma e homologação real em contas oficiais.
- **Bot Telegram Interativo**: Receptor (webhook ou polling `getUpdates`) para processar callbacks humanos reais de aprovação/rejeição.

---

## Out of Scope

| Feature | Reason |
|---------|--------|
| Publicação automática ou simulada em redes sociais no `v1.2` | Excluída intencionalmente para proteger contas e isolar a validação real Discovery-to-Studio sem `MockPublisher` |
| Substituição manual de vídeos na entrada do pipeline | Proibida para garantir validação genuína do `TikTokDiscoveryScraper` e `MediaDownloader` |
| Alterações no frontend React / UI | Fora do escopo operacional do Core E2E |
| Migração `003` (`Asset.status`), `F-03`, `F-04` e `F-05` no `v1.2` | Adiados para `v1.3+` para manter escopo enxuto na primeira execução serializada real |

---

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| INFRA-01 | Phase 16 | Complete |
| INFRA-02 | Phase 16 | Complete |
| REAL-03 | Phase 17 | Complete |
| REAL-04 | Phase 17 | Complete |
| GUARD-01 | Phase 17 | Complete |
| GUARD-02 | Phase 17 | Complete |
| REAL-01 | Phase 18 | Complete |
| REAL-02 | Phase 18 | Complete |
| E2E-01 | Phase 18 | Complete |
| E2E-02 | Phase 18 | Complete |

**Coverage:**
- v1.2 requirements: 10 total
- Mapped to phases: 10
- Unmapped: 0 ✓

---
*Requirements defined: 2026-12-01*  
*Last updated: 2026-12-01 for Milestone v1.2 Real Autonomous Pipeline*
