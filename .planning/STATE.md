---
gsd_state_version: "1.0"
milestone: v1.3
milestone_name: Autonomous Publishing & Production Hardening
current_phase: 21
current_phase_name: Homologação E2E Supervisionada
status: Phase 20 complete — ready for Phase 21
stopped_at: Phase 21 context gathered
last_updated: "2026-12-07T21:11:11.517Z"
last_activity: 2026-12-07
last_activity_desc: Phase 20 complete, ready for Phase 21
state_head: 9421d6134df81597bf5491ba3bec90933c0c0d0d
progress:
  total_phases: 3
  completed_phases: 2
  total_plans: 4
  completed_plans: 4
  percent: 67
---

# Project State

## Project Reference

See: [.planning/PROJECT.md](file:///.planning/PROJECT.md) (updated 2026-12-07)

**Core value:** Automatizar 100% do ciclo de descoberta, produção, supervisão via Telegram e publicação oficial de vídeos curtos ZUNTO!.  
**Current focus:** Phase 21 — Homologação E2E Supervisionada (Telegram → Publicação)

## Current Position

Phase: 21 — Homologação E2E Supervisionada (Telegram → Publicação)
Plan: Not started
Status: Ready to discuss Phase 21
Last activity: 2026-12-07 — Phase 20 complete

## Accumulated Context

### Decisions

*(Decisões históricas de v1.1/v1.2 arquivadas integralmente em [.planning/milestones/v1.2-DECISIONS-ARCHIVE.md](file:///.planning/milestones/v1.2-DECISIONS-ARCHIVE.md).)*

- [Phase 08]: Preservar `StudioService.produce(db, run_id, script) -> Asset` (3 `Asset`s: `audio`, `avatar`, `final_video`) + 2 `Asset`s do `ScriptingService` (`source_video`, `source_audio`).
- [Phase 17]: Travas fail-closed estritas quando `PIPELINE_MOCK_MODE=false` em `FallbackVoiceSynthesizer`, `PublishingService`, `SupervisionService` e `build_default_services()`.
- [Phase 19]: Migration `003` (`Asset.status`, `Asset.purged_at`, `SourceVideo.reservation_token`, `lease_expires_at`, `claimed_run_id`), `SELECT ... FOR UPDATE SKIP LOCKED`, `PipelineRun.status = "completed"` e `ScriptSchema.metadata_json`.
- [Phase 20]: Webhook `POST /api/telegram/webhook` (`X-Telegram-Bot-Api-Secret-Token` + `TELEGRAM_CHAT_ID`) e CLI `viralpanel telegram-poll` com lock Redis `tg:cb` e retenção de 50 callbacks.
- [Phase 20]: `TikTokPublisher` (chunks `5MB–64MB`), `InstagramPublisher` (resumable `rupload`), `YouTubePublisher` (OAuth2 refresh cache + 1 retry `401`) e `PublishingService.publish_asset(..., platforms=...)` com lock Redis `pub:{asset.id}:{platform}`, `SELECT FOR UPDATE` e `pending_reconciliation`.

## Session

**Last session:** 2026-12-07T21:11:11.192Z
**Stopped at:** Phase 21 context gathered
**Resume file:** .planning/phases/21-homologa-o-e2e-supervisionada-telegram-publica-o/21-CONTEXT.md
