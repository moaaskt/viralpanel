# ViralPanel

## What This Is

ViralPanel (marca editorial **ZUNTO!**) é um pipeline autônomo de geração e publicação de conteúdo viral para criadores solo: descobre diariamente vídeos em ascensão no TikTok (nicho de curiosidades, ciência, tecnologia, descobertas e mistérios), aplica triagem visual (`SourceVisualQualityGate`), transcreve com Whisper, gera roteiros originais via Gemini 2.5 Flash / Groq, sintetiza voz neural em pt-BR (Edge-TTS `WordBoundary`), monta o vídeo vertical 9:16 com avatar reaction e legendas karaokê via FFmpeg single-pass, e orquestra aprovação supervisionada no Telegram antes da publicação nas APIs oficiais.

## Current Milestone: v1.3 Autonomous Publishing & Production Hardening

**Goal:** Habilitar publicação social oficial supervisionada via Telegram (TikTok, Instagram Reels, YouTube Shorts), ciclo de vida de assets (`Migration 003`) e resiliência multi-worker em produção.

**Completed in v1.3:**
- **Phase 19:** `Migration 003` (`Asset.status`, `purged_at`), `FOR UPDATE SKIP LOCKED`, retry recovery por `claimed_run_id`, `PipelineRun.status = "completed"` e `ScriptSchema.metadata_json`.
- **Phase 20:** Bot Telegram interativo (`POST /api/telegram/webhook` + `viralpanel telegram-poll`, aprovação granular, fail-closed) e adaptadores oficiais TikTok v2, Meta Graph v21.0 e YouTube Data API v3.

**Remaining in v1.3:**
- **Phase 21:** Homologação E2E supervisionada (Telegram → Publicação oficial registrada no PostgreSQL).

## Core Value

Automatizar 100% do ciclo de descoberta, produção e publicação de vídeos curtos de alta qualidade com consistência diária e controle de qualidade supervisionado via Telegram.

## Milestone Status

- **v1.0 MVP** (2026-11-05) — Pipeline autônomo em modo unitário/mock.
- **v1.1 ZUNTO! Visual Engine** (2026-11-20) — Legendas karaokê, avatar circular, composition 9:16, `MediaQualityValidator` e PostgreSQL 16 ([v1.1-REQUIREMENTS.md](file:///.planning/milestones/v1.1-REQUIREMENTS.md)).
- **v1.2 Real Autonomous Pipeline** (2026-12-02) — Execução E2E real Discovery-to-Studio sem mocks silenciosos ([v1.2-REQUIREMENTS.md](file:///.planning/milestones/v1.2-REQUIREMENTS.md)).
- **v1.3 Autonomous Publishing & Production Hardening** (In Progress) — Phases 19–21 ([REQUIREMENTS.md](file:///.planning/REQUIREMENTS.md)).

## Constraints

- **Tech Stack:** Python 3.12+, PostgreSQL 16, Redis, Celery, FFmpeg, React, Tailwind CSS, Shadcn UI, Docker Compose
- **LLM:** Google Gemini 2.5 Flash / Groq (`openai/gpt-oss-120b`)
- **Áudio & Vídeo:** Edge-TTS pt-BR (`WordBoundary`) / XTTS v2 opcional, `faster-whisper`, FFmpeg single-pass 9:16
- **Publicação:** APIs oficiais diretas (TikTok Content Posting API v2, Meta Graph API v21.0, YouTube Data API v3)
- **Design de UI:** Shadcn UI + Tailwind CSS, paleta limpa sem neon

---
*Last updated: 2026-12-07*
