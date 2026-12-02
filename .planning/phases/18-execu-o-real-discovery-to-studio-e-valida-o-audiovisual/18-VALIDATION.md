---
phase: "18"
slug: "execu-o-real-discovery-to-studio-e-valida-o-audiovisual"
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-02"
---

# Phase 18 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.2.0 + CLI E2E + MediaQualityValidator |
| **Config file** | `pyproject.toml` |
| **Quick run command** | `.venv\Scripts\pytest.exe -q tests/test_phase17_fail_closed.py tests/test_cli.py` |
| **Full suite command** | `.venv\Scripts\pytest.exe -q` |
| **Estimated runtime** | ~90-180 seconds (live E2E) |

---

## Sampling Rate

- **After every task commit:** Run task-specific automated verification
- **After every plan wave:** Run `.venv\Scripts\pytest.exe -q`
- **Before `/gsd-verify-work`:** Full suite + `MediaQualityValidator` + `human-verify` must pass
- **Max feedback latency:** 180 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 18-01-01 | 01 | 1 | REAL-01, REAL-02 | T-18-01 | Credenciais LLM (`GEMINI_API_KEY`/`GROQ_API_KEY`) e Docker PostgreSQL 16 + Redis operacionais sem expor segredos | preflight | `.venv\Scripts\python.exe -c "from viralpanel.config import get_settings; s=get_settings(); assert not s.pipeline_mock_mode and (s.gemini_api_key or s.groq_api_key)"` | ✅ | ⬜ pending |
| 18-01-02 | 01 | 1 | REAL-01, REAL-02, E2E-01 | T-18-02 | Auditoria por `run_id` da execução única `run-pipeline --stop-after production` (`PipelineRun`, `SourceVideo`, `Script`, `5` `Asset`s e `0` `Publication`s) | e2e-live | `.venv\Scripts\python.exe -c "..."` (auditoria por `.last_run_id`) | ✅ | ⬜ pending |
| 18-01-03 | 01 | 1 | E2E-02 | — | `MediaQualityValidator.validate_rendered_video()` aprova `final_reaction_9x16.mp4` (`isinstance(res, ValidationResult)` e `res.is_valid is True`) | automated + human | `.venv\Scripts\python.exe -c "..."` (valida `final_video_path` de `.last_run_id`) | ✅ | ⬜ pending |
| 18-02-01 | 02 | 1 | REAL-01, E2E-02 | T-18-03 | `SourceVisualQualityGate` amostra frames em `TemporaryDirectory` via FFmpeg e diferencia `hard_subs`, `watermark` e texto incidental | unit + integration | `.venv\Scripts\pytest.exe -q tests/test_visual_gate.py` | ❌ W0 | ⬜ pending |
| 18-02-02 | 02 | 1 | REAL-01, E2E-02 | T-18-03 | `ScriptingService.process()` persiste `SourceVideo.status`/`metrics` e remove `source.mp4` + `audio.wav` antes do Whisper | unit | `.venv\Scripts\pytest.exe -q tests/test_visual_gate.py tests/test_phase17_fail_closed.py` | ❌ W0 | ⬜ pending |
| 18-02-03 | 02 | 1 | REAL-01 | — | `_run_pipeline()` captura `SourceVisualQualityError` e avança para o próximo candidato ranqueado | unit | `.venv\Scripts\pytest.exe -q tests/test_celery_tasks.py tests/test_visual_gate.py` | ✅ | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

Existing infrastructure covers all phase requirements.

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Configurar `GEMINI_API_KEY` / `GROQ_API_KEY` (e opcionalmente `TIKTOK_COOKIES_PATH`) no `.env` | REAL-01, REAL-02 | Credenciais privadas do usuário | Editar `.env` localmente antes da execução real |
| Inspeção visual humana do vídeo `final_reaction_9x16.mp4` | E2E-02 | Qualidade visual, enquadramento, legendas e sincronia labial/áudio | Abrir o arquivo `final_reaction_9x16.mp4` gerado e confirmar aprovação |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
