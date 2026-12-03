---
phase: 17-hardening-fail-closed-parada-controlada-e-alinhamento-editor
plan: 02
subsystem: editorial-alignment
tags: [zunto, gemini, metadata, discovery, pytest]
requires:
  - phase: 17-01
    provides: Fail-closed hardening and controlled stop
provides:
  - PERSONA e PROMPT_TEMPLATE em gemini.py alinhados ao nicho ZUNTO!
  - MetadataGenerator (hashtags, tags por plataforma, title fallback e CTAs) alinhado ao nicho ZUNTO!
  - TikTokDiscoveryScraper fallbacks sincronizados com DiscoverySettings()
affects: [phase-18]
tech-stack:
  added: []
  patterns: [DiscoverySettings() as single source of truth for discovery fallbacks]
key-files:
  created: []
  modified:
    - src/viralpanel/scripting/gemini.py
    - src/viralpanel/publishing/metadata.py
    - src/viralpanel/discovery/tiktok.py
    - tests/test_publishing_metadata.py
    - tests/test_gemini_scripting.py
    - tests/test_discovery_service.py
decisions:
  - "Alinhamento integral de PERSONA, PROMPT_TEMPLATE, MetadataGenerator e TikTokDiscoveryScraper ao nicho ZUNTO! (curiosidades, ciência, tecnologia, descobertas e mistérios)"
metrics:
  duration: "3min"
  completed_date: "2026-12-02"
status: complete
commits: 3
plan_head_before: fccda2b6bd932ee207c3bf92a612155b34eb03ab
plan_head_after: 0a691a6
actuals:
  tasks: 3
  commits: 3
---

# Phase 17 Plan 02: Alinhamento Editorial ZUNTO! Summary

Prompts de roteirização (`gemini.py`), gerador de metadados (`metadata.py`), fallbacks residuais de descoberta (`tiktok.py`) e suíte de testes alinhados integralmente à identidade editorial **ZUNTO!** (`curiosidades, ciência, tecnologia, descobertas e mistérios`) com a máxima `"Você não sabia. Agora sabe."`.

## Tasks Completed

| Task | Name | Commit | Files |
| ---- | ---- | ------ | ----- |
| 1 | Alinhar PERSONA e PROMPT_TEMPLATE em gemini.py ao nicho ZUNTO! | `ca0b92c` | `src/viralpanel/scripting/gemini.py` |
| 2 | Alinhar MetadataGenerator (metadata.py) e fallbacks de TikTokDiscoveryScraper (tiktok.py) | `34f7b5f` | `src/viralpanel/publishing/metadata.py`, `src/viralpanel/discovery/tiktok.py` |
| 3 | Atualizar asserções editoriais na suíte de testes para ZUNTO! | `0a691a6` | `tests/test_publishing_metadata.py`, `tests/test_gemini_scripting.py`, `tests/test_discovery_service.py` |

## Deviations from Plan

None - plan executed exactly as written.

## Verification

- `.venv\Scripts\pytest.exe -q tests/test_publishing_metadata.py tests/test_gemini_scripting.py tests/test_discovery_service.py`: **20 passed** in 1.04s.

## Self-Check: PASSED
