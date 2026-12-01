---
phase: "16"
slug: "infraestrutura-postgresql-16-redis-e-integridade-do-schema"
status: draft
nyquist_compliant: false
wave_0_complete: true
created: "2026-12-01"
---

# Phase 16 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | `pytest 9.2.0` (`.venv\Scripts\pytest.exe`) + `.venv\Scripts\alembic.exe` + `.venv\Scripts\python.exe` |
| **Config file** | `pyproject.toml` (`pythonpath = ["src", "."]`, `testpaths = ["tests"]`) |
| **Quick run command** | `.venv\Scripts\pytest.exe -vv tests/test_infra.py tests/test_idempotency.py tests/test_api.py` |
| **Full suite command** | `.venv\Scripts\pytest.exe -q` |
| **Estimated runtime** | ~3 seconds (rápida por tarefa) / ~65 seconds (suíte completa de fim de onda) |

---

## Sampling Rate

- **After every task commit:** Run task-specific automated probe (`< 30s` feedback: pré-checagem estática de `docker-compose.yml` + análise estrutural de filtros do Firewall Windows antes de `docker compose up` com falha conservadora em erro/permissão, `docker compose ps` + bindings efetivos + sonda, `alembic current` + `tests/test_migrations.py` em `viralpanel_test` com sanitização explícita de logs, sonda `SessionLocal` + `IdempotencyManager` + `/api/health` + suíte direcionada `tests/test_infra.py tests/test_idempotency.py tests/test_api.py`)
- **After every plan wave (Etapa obrigatória pós-Task 3):** Run `.venv\Scripts\pytest.exe -q` (~65s, gate completo de suíte; registrar resultado no `16-01-SUMMARY.md`)
- **Before `/gsd-verify-work`:** Full suite (`tests/test_migrations.py` com `0` skips contra `viralpanel_test` + suíte completa `.venv\Scripts\pytest.exe -q`) must be green
- **Max feedback latency:** 30 seconds (por tarefa) / 70 seconds (gate de fase)

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 16-01-01 | 01 | 1 | INFRA-01 | T-16-01 / T-16-03 | Pré-checagem somente leitura de `docker-compose.yml` e análise estrutural de filtros do Firewall Windows (`Program`, `LocalPort`, `LocalIP`, `RemoteIP`, `Protocol`, `Profiles` via `netsh ... verbose` + `Get-NetFirewallApplicationFilter`, detectando `com.docker.backend.exe` por caminho e regras genéricas `Any` programa/porta, falhando conservadoramente em erro/permissão) antes de `docker compose up`; após seguro, `postgres` (5432) + `redis` (6379) saudáveis com bindings efetivos verificados sem expor `.env` | infra / security | Pré-checagem estrutural firewall/compose + `docker compose ps --format json` + bindings/listeners + sonda Python | ✅ `docker-compose.yml` | ⬜ pending |
| 16-01-02 | 01 | 1 | INFRA-01 | T-16-01 / T-16-02 | `alembic upgrade head` aplicado em `viralpanel` até `002 (head)` + `compare_metadata()` == `[]` + `tests/test_migrations.py` em `viralpanel_test` (`0` skips) com sanitização explícita de logs e exceções | integration | `.venv\Scripts\alembic.exe current` + `.venv\Scripts\pytest.exe -vv tests/test_migrations.py` (sanitizado) | ✅ `tests/test_migrations.py` | ⬜ pending |
| 16-01-03 | 01 | 1 | INFRA-02 | T-16-01 / T-16-04 | `SessionLocal` em PostgreSQL 16 real (rollback limpo), `IdempotencyManager` em Redis 7 real (release em `finally`), `/api/health` retornando `healthy`, testes direcionados + gate obrigatório `.venv\Scripts\pytest.exe -q` registrado no SUMMARY | integration | Sonda `.venv\Scripts\python.exe` + `.venv\Scripts\pytest.exe -q tests/test_infra.py tests/test_idempotency.py tests/test_api.py` (seguido de gate obrigatório `.venv\Scripts\pytest.exe -q`) | ✅ `src/viralpanel/database.py` | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

Existing infrastructure covers all phase requirements. Nenhuma alteração ou criação em `tests/` é necessária nesta fase operacional (`src/`, `tests/` e `alembic/` permanecem imutáveis).

---

## Manual-Only Verifications

All phase behaviors have automated verification.

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 70s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
