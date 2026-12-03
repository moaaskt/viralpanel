---
phase: "17"
slug: "hardening-fail-closed-parada-controlada-e-alinhamento-editor"
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-02"
---

# Phase 17 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.2.0 |
| **Config file** | `pyproject.toml` |
| **Quick run command** | `.venv\Scripts\pytest.exe -q tests/test_studio_voice.py tests/test_publishing_service.py tests/test_publishing_metadata.py tests/test_gemini_scripting.py tests/test_celery_tasks.py tests/test_cli.py tests/test_phase17_fail_closed.py` |
| **Full suite command** | `.venv\Scripts\pytest.exe -q` |
| **Estimated runtime** | ~15 seconds |

---

## Sampling Rate

- **After every task commit:** Run quick run command
- **After every plan wave:** Run `.venv\Scripts\pytest.exe -q`
- **Before `/gsd-verify-work`:** Full suite must be green
- **Max feedback latency:** 20 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 17-01-01 | 01 | 1 | GUARD-01, GUARD-02 | T-17-02 | `stop_after="production"` encerra após `StudioService.produce()` sem Telegram/Publishing (`0` publicações) e `SupervisionService` falha fechado | unit/integration | `.venv\Scripts\pytest.exe -q tests/test_celery_tasks.py` | ✅ | ⬜ pending |
| 17-01-02 | 01 | 1 | REAL-04, GUARD-02 | T-17-01 | `PIPELINE_MOCK_MODE=false` bloqueia `MockVoiceSynthesizer` e `MockPublisher` | unit | `.venv\Scripts\pytest.exe -q tests/test_studio_voice.py tests/test_publishing_service.py` | ✅ | ⬜ pending |
| 17-01-03 | 01 | 1 | REAL-04, GUARD-01, GUARD-02 | T-17-01, T-17-02 | Matriz completa de falhas (`GEMINI_API_KEY`/`GROQ_API_KEY`, `TELEGRAM_BOT_TOKEN`, sociais, Edge-TTS, bloqueio de mocks, CLI `--stop-after production`) | unit | `.venv\Scripts\pytest.exe -q tests/test_cli.py tests/test_phase17_fail_closed.py` | ❌ W0 (`test_cli.py`, `test_phase17_fail_closed.py`) | ⬜ pending |
| 17-02-01 | 02 | 1 | REAL-03 | T-17-03 | `PERSONA` e `PROMPT_TEMPLATE` em `gemini.py` alinhados ao nicho ZUNTO! | unit | `.venv\Scripts\pytest.exe -q tests/test_gemini_scripting.py` | ✅ | ⬜ pending |
| 17-02-02 | 02 | 1 | REAL-03 | — | `MetadataGenerator` e fallbacks de `tiktok.py` alinhados ao nicho ZUNTO! e `DiscoverySettings()` | unit | `.venv\Scripts\pytest.exe -q tests/test_discovery_service.py` | ✅ | ⬜ pending |
| 17-02-03 | 02 | 1 | REAL-03 | — | Asserções editoriais atualizadas para ZUNTO! em `test_publishing_metadata.py`, `test_gemini_scripting.py`, `test_discovery_service.py` | unit | `.venv\Scripts\pytest.exe -q tests/test_publishing_metadata.py tests/test_gemini_scripting.py tests/test_discovery_service.py` | ✅ | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [x] `tests/test_cli.py` — cobertura do subcomando `run-pipeline --stop-after production` e propagação de argumentos
- [x] `tests/test_phase17_fail_closed.py` — matriz de testes de falha (`FallbackScriptWriter`, `SupervisionService`, `PublishingService`, `FallbackVoiceSynthesizer`, bloqueio de mocks e parada controlada)

---

## Manual-Only Verifications

All phase behaviors have automated verification.

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 20s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
