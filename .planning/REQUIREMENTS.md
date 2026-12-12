# Requirements: Milestone v1.3 — Autonomous Publishing & Production Hardening

**Defined:** 2026-12-02  
**Core Value:** Completar o ciclo autônomo supervisionado com publicação oficial nas plataformas configuradas (TikTok, Instagram Reels, Facebook Pages Reels, YouTube Shorts), Bot Telegram interativo, ciclo de vida de assets (`Migration 003`) e resiliência multi-worker.

---

## v1.3 Requirements

### Ciclo de Vida de Assets & Banco (`ASSET`)
- [x] **ASSET-01 (`F-08`):** Adição da coluna `Asset.status` e migração Alembic `003_add_status_to_assets.py` para rastreio de expiração/purga (`"purged"`) em `StorageManager.cleanup_old_runs()` com zero schema drift em PostgreSQL 16.

### Concorrência, Recuperação & API (`CORE`)
- [ ] **CORE-01 (`F-03`):** Padronização canônica de `PipelineRun.status` entre `tasks.py` e `api/routes.py` (`"completed"`).
- [ ] **CORE-02 (`F-04`):** Seleção atômica multi-worker via `SELECT ... FOR UPDATE SKIP LOCKED`, leases configuráveis e fencing tokens (`reservation_token`).
- [ ] **CORE-03 (`F-05`):** Retomada segura de candidatos em estágio intermediário (`analyzing`/`scripted`) vinculados ao `run_id` em retries do Celery.
- [ ] **CORE-04 (`F-09/F-11/F-13`):** Exposição de `metadata_json` no `ScriptSchema` da API REST, rollbacks explícitos adicionais e remoção de dead code residual em `SupervisionService`.

### Supervisão Telegram & Publicação Oficial (`PUB`)
- [x] **PUB-01:** Bot Telegram interativo (webhook ou polling `getUpdates`) processando callbacks humanos reais de aprovação/rejeição com preview de vídeo antes da publicação.
- [x] **PUB-02 (`F-02`):** Publicação oficial com upload binário em chunks na **TikTok Content Posting API v2**, resumable upload na **Meta Graph API v21.0** (Instagram Reels) e OAuth 2.0 token refresh + stream multipart na **YouTube Data API v3**, com aprovação granular por plataforma.
- [ ] **PUB-03:** Homologação E2E supervisionada com aprovação via Telegram e publicação oficial em qualquer plataforma social configurada no `.env` (incluindo **Facebook Pages Reels**, TikTok, Instagram Reels e YouTube Shorts), com registro e auditoria completa de `PipelineRun` e `Publication`s no PostgreSQL 16.

---

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| ASSET-01 | Phase 19 | Complete |
| CORE-01 | Phase 19 | Complete |
| CORE-02 | Phase 19 | Complete |
| CORE-03 | Phase 19 | Complete |
| CORE-04 | Phase 19 | Complete |
| PUB-01 | Phase 20 | Complete |
| PUB-02 | Phase 20 | Complete |
| PUB-03 | Phase 21 | Pending |

**Coverage:** 8 requirements total, 8 mapped, 0 unmapped ✓
