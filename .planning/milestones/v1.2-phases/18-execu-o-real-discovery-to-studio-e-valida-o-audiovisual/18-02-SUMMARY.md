---
phase: 18-execu-o-real-discovery-to-studio-e-valida-o-audiovisual
plan: 02
subsystem: media-visual-gate
tags: [rapidocr, ffmpeg, visual-quality-gate, scripting, celery]
requires: []
provides:
  - SourceVisualQualityGate with distributed frame sampling (5%-95%, up to 12 frames)
  - RapidOCREngine with fail-closed VisualGateTechnicalError
  - ScriptingService pre-Whisper visual screening and idempotent cleanup
  - Candidate loop fallback in _run_pipeline on SourceVisualQualityError
affects:
  - src/viralpanel/media/visual_gate.py
  - src/viralpanel/scripting/service.py
  - src/viralpanel/tasks.py
tech-stack:
  added: [rapidocr-onnxruntime>=1.2.3]
  patterns: [Protocol-based OCR abstraction, fail-closed technical errors, idempotent media cleanup]
key-files:
  created:
    - src/viralpanel/media/visual_gate.py
    - tests/test_visual_gate.py
  modified:
    - pyproject.toml
    - src/viralpanel/scripting/service.py
    - src/viralpanel/tasks.py
    - tests/test_celery_tasks.py
decisions:
  - "OCR detects persistent textual watermarks (@username, tiktok) and hard-subs, not pure graphic logos without text (v1 limitation documented)"
  - "Technical failures (ocr_unavailable, ocr_error, ffmpeg_error, ffprobe_timeout, ffmpeg_timeout) fail closed via VisualGateTechnicalError without silent approval"
  - "src/viralpanel/studio/* and src/viralpanel/branding.py kept 100% untouched"
status: complete
commits: 3
plan_head_before: ca20287e0df997277b0081a5be68c1a78021f2f4
plan_head_after: bedc445
completed: 2026-12-02
---

# Phase 18 Plan 02: SourceVisualQualityGate Summary

Implemented `SourceVisualQualityGate` (`gap_closure: true`) with distributed FFmpeg frame sampling and local `RapidOCR` to reject source videos containing embedded subtitles (`hard_subs`) or persistent third-party textual watermarks (`watermark`) before Whisper transcription, while preserving `src/viralpanel/studio/*` and `src/viralpanel/branding.py` untouched.

## Tasks Completed

| Task | Name | Commit | Key Files |
|------|------|--------|-----------|
| 1 | Criar SourceVisualQualityGate modular com amostragem distribuída, RapidOCR e testes unitários | `e7d8f7e` | `pyproject.toml`, `src/viralpanel/media/visual_gate.py`, `tests/test_visual_gate.py` |
| 2 | Integrar SourceVisualQualityGate em ScriptingService.process() antes do Whisper | `b4f7f13` | `src/viralpanel/scripting/service.py` |
| 3 | Tratar SourceVisualQualityError no loop de candidatos de _run_pipeline() e validar integração | `bedc445` | `src/viralpanel/tasks.py`, `tests/test_celery_tasks.py` |

## Verification

- `RapidOCR` installed in `.venv` (Python 3.14.7) and verified via direct import and instantiation (`RapidOCR()`).
- Targeted suites:
  - `.venv\Scripts\pytest.exe -q tests/test_visual_gate.py` -> `8 passed`
  - `.venv\Scripts\pytest.exe -q tests/test_visual_gate.py tests/test_gemini_scripting.py` -> `23 passed`
  - `.venv\Scripts\pytest.exe -q tests/test_visual_gate.py tests/test_celery_tasks.py` -> `14 passed`
- Full suite: `.venv\Scripts\pytest.exe -q` -> `215 passed, 1 skipped`
- `git diff e7d8f7e~1..HEAD --stat -- src/viralpanel/studio/ src/viralpanel/branding.py` -> empty (100% untouched).

## Deviations from Plan

None - plan executed as written.

## Self-Check: PASSED
