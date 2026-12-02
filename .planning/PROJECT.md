# ViralPanel

## What This Is

ViralPanel (marca editorial **ZUNTO!**) é um pipeline autônomo de geração e publicação de conteúdo viral para criadores solo. Ele automatiza o ciclo de produção: descobre diariamente os vídeos em maior ascensão no TikTok no nicho de curiosidades, ciência, tecnologia, descobertas e mistérios, extrai o tema e estrutura com Whisper, cria roteiros originais e persuasivos via Gemini 2.5 Flash / Groq, produz áudio neural em pt-BR (Edge-TTS com `WordBoundary`, ou XTTS opcional), monta o vídeo final vertical (9:16) com avatar virtual estático em formato reaction e legendas karaokê via FFmpeg single-pass, e prepara/orquestra a publicação nas APIs oficiais.

## Current Milestone: v1.2 Real Autonomous Pipeline

**Goal:** Comprovar e consolidar a execução real ponta a ponta do pipeline ZUNTO! em PostgreSQL 16 + Redis, desde a descoberta automática no TikTok até a geração, persistência e validação audiovisual do vídeo final no Studio, com proteções estritas fail-closed e sem publicação social.

**Target features:**
- Infraestrutura operacional PostgreSQL 16 + Redis via Docker Compose e migrações Alembic (`002` head) com zero schema drift
- Discovery e Downloader reais no TikTok + transcrição Whisper + roteirista Gemini/Groq e Edge-TTS sem fallbacks silenciosos para mocks
- Alinhamento editorial ZUNTO! completo (`PERSONA`, `PROMPT_TEMPLATE`, `MetadataGenerator.DEFAULT_HASHTAGS` e fallbacks de `TikTokDiscoveryScraper`)
- Execução controlada com parada garantida no Studio e travas fail-closed impedindo publicação acidental ou `MockPublisher`
- Validação técnica (`MediaQualityValidator`) e inspeção humana de um ciclo real completo persistido no PostgreSQL

## Core Value

Automatizar 100% do ciclo de descoberta, produção e publicação de vídeos curtos de alta qualidade com consistência diária (meta de 6 vídeos por dia) e controle de qualidade supervisionado via Telegram, liberando o criador solo da rotina de produção manual.

## Milestone Status

- **v1.0 MVP**: Shipped (2026-11-05) — Pipeline autônomo ponta a ponta validado em modo unitário/mock.
- **v1.1 ZUNTO! Visual Engine**: Shipped (2026-11-20) — Motor de legendas karaokê desacoplado, avatar circular reaction, composition stage 9:16 com backdrop cinematográfico, roteirista Gemini e zero schema drift em PostgreSQL 16 (`POSTGRES-16-CI-EXECUTION` validada no GitHub Actions).
- **v1.2 Real Autonomous Pipeline**: In Progress (started 2026-12-01, Phase 16 complete) — Consolidação operacional, proteções fail-closed, alinhamento editorial ZUNTO! e primeira execução E2E real Discovery-to-Studio sem publicação social.

## Business Context

- **Customer**: Criador de conteúdo solo focado em desenvolvimento pessoal, produtividade e motivação
- **Revenue model**: Monetização de plataformas sociais, tráfego orgânico, visualizações e parcerias/patrocínios
- **Success metric**: 6 vídeos originais publicados por dia com retenção alta e zero intervenção além da aprovação no Telegram
- **Strategy notes**: Baseado nas especificações arquiteturais documentadas em `docs/Arquitetura Sistema Autônomo de Geração de Conteúdo Viral.pdf`

## Requirements

### Validated

- [x] RF01: Execução agendada diária às 01:00 (America/Sao_Paulo) e orquestração de tarefas distribuídas via Celery + Redis *(v1.0)*
- [x] RF02: Módulo Discovery de vídeos virais no TikTok no nicho de desenvolvimento pessoal via scraper próprio (Playwright + yt-dlp) *(v1.0)*
- [x] RF03: Algoritmo de cálculo de score de viralidade configurável via YAML (views mínimas, likes/views ratio, taxa de crescimento em 24h) *(v1.0)*
- [x] RF04: Seleção do melhor vídeo candidato por score com filtro de descarte para itens já processados *(v1.0)*
- [x] RF05: Download automatizado do vídeo candidato e extração de áudio isolado via yt-dlp e FFmpeg *(v1.0)*
- [x] RF06: Transcrição de áudio com marcação de tempo (timestamps) usando Whisper / faster-whisper *(v1.0)*
- [x] RF07: Geração de roteiro original com Gemini 2.5 Flash com estrutura rígida (gancho 0–3s, desenvolvimento 4–45s, CTA final) *(v1.0)*
- [x] RF08: Módulo de voz com interface modular para voz clonada do criador utilizando XTTS / Voice Studio *(v1.0)*
- [x] RF09: Geração do avatar virtual (formato reaction em overlay) e composição do vídeo final 9:16 com legendas automáticas via FFmpeg *(v1.0)*
- [x] RF10: Integração de publicação direta com APIs oficiais: TikTok Content Posting API, Meta Graph API (Instagram Reels) e YouTube Data API v3 *(v1.0)*
- [x] RF11: Bot no Telegram para observabilidade em tempo real e modo supervisionado (aprovação/rejeição com preview de vídeo antes da postagem) *(v1.0)*
- [x] RF12: Persistência relacional em PostgreSQL (modelos: source_videos, scripts, assets, publications, runs) *(v1.0)*
- [x] RF13: Painel web administrativo em React + Chakra UI (design limpo, profissional, sem neon) para monitoramento de filas, histórico e métricas *(v1.0)*
- [x] RF14: Motor de legendas desacoplado, sem duplicações e estilização ASS/SRT ZUNTO! com Active Word Highlight (karaokê) *(v1.1)*
- [x] RF15: Avatar reaction com recorte circular suave (RGBA PNG em MP4), borda amarela de 3px e safe zone vertical ($X \le 940$, $Y=1320..1600$) *(v1.1)*
- [x] RF16: Video Composer em single-pass FFmpeg com composição determinística 9:16 e Cinematic Backdrop (desfocado e escurecido) para 16:9 *(v1.1)*
- [x] RF17: Identidade visual ZUNTO! integrada (#0A0A0A, #FACC15, #FFFFFF) e slogan contextual sem repetição mecânica forçada *(v1.1)*
- [x] RF18: Roteirista Gemini 2.5 Flash com ganchos fortes de 0-3s, CTA dinâmico e rastreabilidade factual em metadata_json *(v1.1)*
- [x] RF19: Módulo MediaQualityValidator para validação de integridade audiovisual automatizada combinada com inspeção humana *(v1.1)*
- [x] RF20: Deduplicação e normalização canônica de URLs do TikTok com limpeza atômica em retries de download *(v1.1)*
- [x] RF21: Migração incremental 002 (metadata_json), injeção dinâmica de conexão no Alembic e zero schema drift em PostgreSQL 16 *(v1.1)*
- [x] **INFRA-01**: PostgreSQL 16 e Redis operacionais via Docker Compose (`127.0.0.1`) com migração Alembic até `002 (head)` e zero schema drift *(v1.2 — Phase 16)*
- [x] **INFRA-02**: Orquestrador validado contra PostgreSQL 16 e Redis reais sem `sqlite://` ou `fakeredis` *(v1.2 — Phase 16)*

### Active

- [ ] **REAL-01**: Descoberta e download automáticos reais no TikTok (`TikTokDiscoveryScraper(use_fallback=False)` + `MediaDownloader`) aderentes a `config/scoring.yaml`
- [ ] **REAL-02**: Transcrição real via `WhisperTranscriber` com portão de fala mínima e limpeza atômica de mídia órfã
- [ ] **REAL-03**: Roteirização real via `GeminiScriptWriter`/`GroqScriptWriter` com alinhamento editorial completo ZUNTO! (`PERSONA`, `PROMPT_TEMPLATE`, `MetadataGenerator.DEFAULT_HASHTAGS` e fallbacks de `TikTokDiscoveryScraper`)
- [ ] **REAL-04**: Síntese de voz real via `EdgeTTSVoiceSynthesizer` com trava fail-closed em `FallbackVoiceSynthesizer` quando `PIPELINE_MOCK_MODE=false`
- [ ] **GUARD-01**: Modo de execução controlada com parada explícita após `StudioService.produce()`, sem invocar Telegram nem `PublishingService`
- [ ] **GUARD-02**: Travas fail-closed em `PublishingService` e `build_default_services` impedindo instanciação silenciosa de `MockPublisher` e `MockTelegramClient` quando `PIPELINE_MOCK_MODE=false`
- [ ] **E2E-01**: Execução real completa Discovery-to-Studio persistindo `PipelineRun`, `SourceVideo`, `Script`, os 2 `Asset`s de `ScriptingService` (`source_video`, `source_audio`) e os 3 `Asset`s principais do contrato de `StudioService.produce()` (`audio`, `avatar`, `final_video`), com `0` registros em `publications`
- [ ] **E2E-02**: Validação técnica (`MediaQualityValidator`) e inspeção visual humana aprovando o vídeo `final_reaction_9x16.mp4` real produzido

### Out of Scope

- Uso da API Oficial de Pesquisa do TikTok para discovery no v1 — evitado devido a restrições de aprovação burocrática; priorizado scraper próprio com Playwright + yt-dlp
- Ferramentas agregadoras terceiras de agendamento (Buffer, Ayrshare, Hootsuite) — substituídas por integrações diretas nas APIs oficiais
- Publicação automática social (TikTok, Instagram Reels, YouTube Shorts) no escopo do `v1.2` — excluída intencionalmente desta validação para proteger contas e isolar a homologação real do Core Discovery-to-Studio
- Substituição manual de vídeos na entrada da esteira — proibida para não mascarar falhas reais de Discovery/Downloader no TikTok
- Migração `003` (`Asset.status` — F-08), padronização `success/completed` (F-03), `FOR UPDATE SKIP LOCKED` (F-04) e retry recovery (F-05) no `v1.2` — adiados deliberadamente para milestone futuro para manter foco cirúrgico na primeira execução serializada real
- Cores neon e layout sobrecarregado no frontend — restrição explícita de UI moderna, minimalista e limpa com Shadcn UI (sem alterações de UI React no `v1.2`)

## Context

- **Ambiente de Execução**: VPS Linux / host local Docker Compose com PostgreSQL 16, Redis 7, Celery Worker, Celery Beat, backend Python 3.12+ e frontend React (Shadcn UI + Tailwind CSS)
- **Arquitetura em Módulos**: Módulos independentes com contratos claros de entrada e saída (Scheduler, Discovery, Scoring, Downloader, Transcriber, Scriptwriter, Voice, Avatar, Composer, Publisher, Notifier); contrato preservado da Phase 08 de `StudioService.produce()` retornando `final_video` e persistindo 3 `Asset`s (`audio`, `avatar`, `final_video`) além dos 2 `Asset`s de entrada do `ScriptingService` (`source_video`, `source_audio`)
- **Direitos Autorais e Políticas**: O vídeo de origem serve estritamente para extração analítica de temas e ganchos; o roteiro gerado é 100% original e transformado para evitar penalidades de conteúdo reciclado e reivindicações de direitos autorais

## Constraints

- **Tech Stack**: Python 3.12+, PostgreSQL 16, Redis, Celery, FFmpeg, React, Tailwind CSS, Shadcn UI, Docker Compose
- **LLM**: Google Gemini 2.5 Flash (com fallback Gemini 2.5 Flash Lite e Groq Llama 3.3 70B) para geração de roteiros originais e estruturados
- **Áudio & Vídeo**: Edge-TTS pt-BR com `WordBoundary` (e suporte modular a XTTS v2 opcional), faster-whisper para transcrição, FFmpeg single-pass para renderização 9:16 e composição
- **Publicação**: APIs oficiais diretas (TikTok, Meta Graph API, YouTube Data API v3) — desativadas no escopo do `v1.2`
- **Design de UI**: Shadcn UI + Tailwind CSS com paleta limpa e profissional, suporte a Dark/Light Mode, estritamente sem neon

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Scraper próprio com Playwright + yt-dlp | Controle total sobre métricas e velocidade sem custo de serviços terceiros ou burocracia de aprovação | — Pending |
| Gemini 2.5 Flash para geração de roteiros | Custo reduzido, latência baixa e alta criatividade com aderência à estrutura (gancho 3s + desenvolvimento + CTA) | — Pending |
| Modo supervisionado via Telegram no início | Permite validar a qualidade dos vídeos e ganchos gerados antes de liberar publicação 100% autônoma | — Pending |
| Interface modular para síntese de Voz e Avatar | Facilita uso de mock/APIs em nuvem durante o desenvolvimento inicial e suporte a Edge-TTS/XTTS locais | — Pending |
| Publicação direta via APIs oficiais | Reduz custo de intermediários (Ayrshare/Buffer) e previne pontos únicos de falha externos | — Pending |
| Pipeline primeiro (CLI/Telegram), Painel web em seguida | Valida o núcleo de valor do negócio e o pipeline funcional antes do esforço de interface frontend | — Pending |
| Escopo Discovery-to-Studio no v1.2 com parada antes de publicação/Telegram | Comprova todo o fluxo real sem expor contas sociais nem depender de tokens externos ou mocks silenciosos | — Pending |
| Adiar F-08 (Migração 003), F-03, F-04 e F-05 para v1.3+ | Evita inflar o escopo do v1.2; `models.py` já possui zero drift contra `002` para execução serializada | — Pending |
| Binds Docker Compose restritos a `127.0.0.1` e banco `viralpanel_test` isolado no Compose | Impede exposição externa de PostgreSQL/Redis sob regras públicas do `com.docker.backend.exe` e isola testes destrutivos do banco runtime `viralpanel` | ✓ Good (Phase 16) |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-12-02 after Phase 16*

