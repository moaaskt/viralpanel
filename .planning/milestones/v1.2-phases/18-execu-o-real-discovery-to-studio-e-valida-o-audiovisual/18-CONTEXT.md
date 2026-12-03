# Phase 18: Execução Real Discovery-to-Studio e Validação Audiovisual - Context

**Gathered:** 2026-12-02
**Status:** Ready for planning

<domain>
## Phase Boundary

Comprovar empiricamente o funcionamento integrado real de Discovery e Downloader no TikTok (`TikTokDiscoveryScraper(use_fallback=False)` + `MediaDownloader`), transcrição `WhisperTranscriber` com portão de fala mínima, roteirização via `GeminiScriptWriter`/`GroqScriptWriter` com alinhamento ZUNTO!, síntese neural `EdgeTTSVoiceSynthesizer` e composição FFmpeg `StudioService.produce()` em um ciclo completo real (`PIPELINE_MOCK_MODE=false`, `stop_after="production"`) contra PostgreSQL 16 + Redis reais, com validação técnica (`MediaQualityValidator`) e inspeção visual humana do `final_reaction_9x16.mp4` produzido.

</domain>

<decisions>
## Implementation Decisions

### Pré-requisitos de Credenciais & Cookies (`REAL-01`, `REAL-02`)
- **D-01:** Incluir um checkpoint humano pré-execução (`checkpoint:human-action`) no plano da Phase 18 para o usuário configurar `GEMINI_API_KEY` e/ou `GROQ_API_KEY` (e opcionalmente `TIKTOK_COOKIES_PATH` caso o TikTok exija sessão) no `.env` antes da execução real do pipeline.

### Execução E2E Real Discovery-to-Studio (`E2E-01`)
- **D-02:** Executar o fluxo oficial via CLI `viralpanel run-pipeline --stop-after production` com `PIPELINE_MOCK_MODE=false` contra PostgreSQL 16 + Redis reais, usando coleta automática do `TikTokDiscoveryScraper(use_fallback=False)` (sem vídeo manual substituto) e preservando o contrato da Phase 08 (`PipelineRun`, `SourceVideo` com `score > 0.0`, `Script` com `metadata_json`, `2` `Asset`s de `ScriptingService.process()` + `3` `Asset`s de `StudioService.produce()`, e `0` registros em `publications`).

### Validação Técnica e Inspeção Visual Humana (`E2E-02`)
- **D-03:** Validar tecnicamente o arquivo `final_reaction_9x16.mp4` com `MediaQualityValidator.validate_rendered_video() == True` e encerrar com um checkpoint `human-verify` apresentando o caminho do vídeo, métricas do `MediaQualityValidator` e contagem persistida no PostgreSQL (`2 + 3` `Asset`s, `0` `publications`) para aprovação visual humana.

### Triagem Visual das Fontes (`SourceVisualQualityGate` — Gap Closure pós-reprovação `human-verify`)
- **D-04:** Criar componente modular e testável (`SourceVisualQualityGate`) para avaliação visual das fontes antes da produção, utilizando FFmpeg para amostragem de frames e OCR local para detecção de texto.
- **D-05:** Diferenciar legendas embutidas (hard-subs), marcas-d'água persistentes (`@usuario` / logos fixos) e texto incidental da própria cena, usando critérios configuráveis de confiança, persistência temporal e região da imagem (nunca rejeitar automaticamente apenas porque existe texto em algum frame).
- **D-06:** Rejeitar fontes inadequadas com motivos estruturados e rastreáveis, preservando os metadados da fonte e o motivo da rejeição no PostgreSQL (`SourceVideo.metrics` + `SourceVideo.status`), garantindo limpeza segura dos arquivos temporários e avanço para o próximo candidato no loop de `_run_pipeline()`.
- **D-07:** Nunca remover, apagar, ocultar ou mascarar marcas-d'água e atribuições de terceiros; preservar integralmente a identidade visual, as legendas karaokê e o Studio atual.
- **D-08:** Restrições de escopo: não implementar geração de vídeos por IA, não integrar Pexels/Pixabay/Veo/ComfyUI agora e não alterar o Studio sem justificativa técnica.

### the agent's Discretion
- Tratamento de limpeza/reexecução caso o `IdempotencyManager` no Redis já possua lock para a `run_date` corrente durante testes repetidos.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

- `.planning/ROADMAP.md` — Goal, Requirements (`REAL-01`, `REAL-02`, `E2E-01`, `E2E-02`) e Success Criteria da Phase 18
- `.planning/REQUIREMENTS.md` — Definições formais dos requisitos e contrato de `Asset`s da Phase 08
- `.planning/PROJECT.md` — Constraints e identidade ZUNTO!
- `config/scoring.yaml` — Configuração editorial e de scoring do Discovery

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `src/viralpanel/cli.py` (`run-pipeline --stop-after production`): Adicionado na Phase 17 para disparar `trigger_daily_pipeline(stop_after="production")`.
- `src/viralpanel/studio/validator.py` (`MediaQualityValidator.validate_rendered_video()`): Validador técnico completo de vídeo 9:16.
- `src/viralpanel/scripting/service.py` (`ScriptingService.process()`): Portão pós-Whisper (`MIN_SPEECH_WORDS = 15`) e limpeza atômica de mídia órfã em `InsufficientSpeechError`.

</code_context>

<specifics>
## Specific Ideas

- Nunca usar vídeos manuais substitutos na entrada do pipeline.
- Nunca expor valores de `.env` (chaves de API, senhas, `DATABASE_URL`) em logs, relatórios ou saídas de terminal.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 18-Execução Real Discovery-to-Studio e Validação Audiovisual*
*Context gathered: 2026-12-02*
