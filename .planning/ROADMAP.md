# Roadmap: ViralPanel

## Milestones

- 🏁 **v1.0 ViralPanel MVP** — Phases 1–7 (Completed 2026-11-05, archived to [.planning/milestones/v1.0-ROADMAP.md](file:///.planning/milestones/v1.0-ROADMAP.md))
- 🏁 **v1.1 ZUNTO! Visual Engine** — Phases 8–15 (Completed 2026-11-20, archived to [.planning/milestones/v1.1-ROADMAP.md](file:///.planning/milestones/v1.1-ROADMAP.md))
- 🏁 **v1.2 Real Autonomous Pipeline** — Phases 16–18 (Completed 2026-12-02, archived to [.planning/milestones/v1.2-ROADMAP.md](file:///.planning/milestones/v1.2-ROADMAP.md))
- 🚧 **v1.3 Autonomous Publishing & Production Hardening** — Phases 19–21 (In Progress, started 2026-12-02)

---

## Milestone v1.3 — Autonomous Publishing & Production Hardening

**Objetivo Central:** Habilitar publicação social oficial supervisionada via Telegram (TikTok, Instagram Reels, YouTube Shorts), ciclo de vida de assets (`Migration 003`) e resiliência multi-worker em produção.

### Phase Overview

- [x] **Phase 19: Asset Lifecycle (`Migration 003`), Concorrência Multi-Worker e API** — `Asset.status` (`F-08`), padronização `completed` (`F-03`), `FOR UPDATE SKIP LOCKED` (`F-04`), retry recovery (`F-05`) e `metadata_json` na API (`F-09`). (completed 2026-12-06)
- [x] **Phase 20: Bot Telegram Interativo & Publicação Social Oficial** — Receptor interativo de callbacks no Telegram e adaptadores reais TikTok v2, Meta Graph v21.0 e YouTube Data API v3 (`F-02`). (completed 2026-12-07)
- [ ] **Phase 21: Homologação E2E Supervisionada (Telegram → Publicação)** — Validação ponta a ponta com aprovação humana no Telegram e publicação real/homologada registrada no PostgreSQL.

---

## Phase Details

### Phase 19: Asset Lifecycle (`Migration 003`), Concorrência Multi-Worker e API
**Goal:** Implementar ciclo de vida de `Asset` (`Asset.status` e `Asset.purged_at` via Migration `003`), padronizar `PipelineRun.status = "completed"`, adicionar seleção atômica multi-worker (`SELECT ... FOR UPDATE SKIP LOCKED`, `reservation_token`, `lease_expires_at`, `claimed_run_id`) e expor `metadata_json` em `ScriptSchema` com limpeza de dead code residual.  
**Depends on:** Milestone v1.2 concluído  
**Requirements:** ASSET-01, CORE-01, CORE-02, CORE-03, CORE-04  
**Plans:** 2/2 plans complete
- [x] 19-01-PLAN.md
- [x] 19-02-PLAN.md

### Phase 20: Bot Telegram Interativo & Publicação Social Oficial
**Goal:** Implementar receptor interativo de callbacks no Telegram e adaptadores reais TikTok v2, Meta Graph v21.0 e YouTube Data API v3 (`F-02`).  
**Depends on:** Phase 19  
**Requirements:** PUB-01, PUB-02  
**Plans:** 2/2 plans complete
- [x] 20-01-PLAN.md
- [x] 20-02-PLAN.md

### Phase 21: Homologação E2E Supervisionada (Telegram → Publicação)
**Goal:** Validar ponta a ponta com aprovação humana no Telegram e registro de publicações no PostgreSQL.  
**Depends on:** Phase 20  
**Requirements:** PUB-03  

---

## Progress

| Phase | Milestone | Plans Complete | Status | Completed |
|---|---|---|---|---|
| 19. Asset Lifecycle, Concorrência e API | v1.3 | 2/2 | Complete    | 2026-12-06 |
| 20. Bot Telegram & Publicação Oficial | v1.3 | 2/2 | Complete    | 2026-12-07 |
| 21. Homologação E2E Supervisionada | v1.3 | 1/2 | In Progress | — |
