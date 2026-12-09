---
gsd_state_version: "1.0"
milestone: v1.3
milestone_name: Autonomous Publishing & Production Hardening
current_phase: 21
current_phase_name: Homologação E2E Supervisionada
current_plan: 2
status: Phase 21 in progress — Wave 1 (21-00) complete
stopped_at: Completed 21-00-PLAN.md
last_updated: "2026-12-09T17:55:23.518Z"
last_activity: 2026-12-09
last_activity_desc: Completed Plan 21-00 (FacebookPublisher & Official Integration)
state_head: e2eb4df8bc00d1c0fc61082244c78b8d65bb2a2d
progress:
  total_phases: 3
  completed_phases: 2
  total_plans: 6
  completed_plans: 5
  percent: 67
---

# Project State

## Project Reference

See: [.planning/PROJECT.md](file:///.planning/PROJECT.md) (updated 2026-12-07)

**Core value:** Automatizar 100% do ciclo de descoberta, produção, supervisão via Telegram e publicação oficial de vídeos curtos ZUNTO!.  
**Current focus:** Phase 21 — Homologação E2E Supervisionada (Telegram → Publicação)

## Current Position

Phase: 21 — Homologação E2E Supervisionada (Telegram → Publicação)
Current Plan: 2
Total Plans in Phase: 2
Status: Wave 1 (21-00) complete — ready for Wave 2 (21-01)
Last activity: 2026-12-09 — Completed 21-00-PLAN.md
Progress: [███████░░░] 67%

## Accumulated Context

### Decisions

*(Decisões históricas de v1.1/v1.2 arquivadas integralmente em [.planning/milestones/v1.2-DECISIONS-ARCHIVE.md](file:///.planning/milestones/v1.2-DECISIONS-ARCHIVE.md).)*

- [Phase 08]: Preservar `StudioService.produce(db, run_id, script) -> Asset` (3 `Asset`s: `audio`, `avatar`, `final_video`) + 2 `Asset`s do `ScriptingService` (`source_video`, `source_audio`).
- [Phase 17]: Travas fail-closed estritas quando `PIPELINE_MOCK_MODE=false` em `FallbackVoiceSynthesizer`, `PublishingService`, `SupervisionService` e `build_default_services()`.
- [Phase 19]: Migration `003` (`Asset.status`, `Asset.purged_at`, `SourceVideo.reservation_token`, `lease_expires_at`, `claimed_run_id`), `SELECT ... FOR UPDATE SKIP LOCKED`, `PipelineRun.status = "completed"` e `ScriptSchema.metadata_json`.
- [Phase 20]: Webhook `POST /api/telegram/webhook` (`X-Telegram-Bot-Api-Secret-Token` + `TELEGRAM_CHAT_ID`) e CLI `viralpanel telegram-poll` com lock Redis `tg:cb` e retenção de 50 callbacks.
- [Phase 20]: `TikTokPublisher` (chunks `5MB–64MB`), `InstagramPublisher` (resumable `rupload`), `YouTubePublisher` (OAuth2 refresh cache + 1 retry `401`) e `PublishingService.publish_asset(..., platforms=...)` com lock Redis `pub:{asset.id}:{platform}`, `SELECT FOR UPDATE` e `pending_reconciliation`.
- [Phase 21]: FacebookPublisher via Meta Graph API v27.0 /{page_id}/video_reels (START/UPLOAD/FINISH + permalink_url), pending_reconciliation on post-upload timeouts, and granular Telegram 'Facebook' approval button.

## Session

**Last session:** 2026-12-09T17:54:51.982Z
**Stopped at:** Completed 21-00-PLAN.md
**Resume file:** .planning/phases/21-homologa-o-e2e-supervisionada-telegram-publica-o/21-01-PLAN.md

## Performance Metrics

| Plan | Duration | Tasks | Files |
|------|----------|-------|-------|
| Phase 21 P00 | 8min | 3 tasks | 14 files |
