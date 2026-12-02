# Phase 19: Asset Lifecycle (`Migration 003`), Concorrência Multi-Worker e API - Context

**Gathered:** 2026-12-02
**Status:** Ready for planning

<domain>
## Phase Boundary

Implementar o ciclo de vida de `Asset` (`Asset.status` + `Asset.purged_at` via Migration `003`), padronizar `PipelineRun.status = "completed"`, adicionar seleção atômica multi-worker (`SELECT ... FOR UPDATE SKIP LOCKED`, `reservation_token`, `lease_expires_at` e retomada por `run_id` em retries Celery) e expor `metadata_json` em `ScriptSchema` com limpeza de dead code residual em `SupervisionService`.

</domain>

<decisions>
## Implementation Decisions

### Asset Lifecycle & Migration 003 (`ASSET-01`)
- **D-01:** Adicionar `Asset.status` (`String(32)`, default `"active"`, `index=True`) e `Asset.purged_at` (`DateTime(timezone=True)`, `nullable=True`) na Migration `003` (preservando `001` e `002` imutáveis), marcando `"purged"` e `purged_at` em `StorageManager.cleanup_old_runs()` com zero schema drift em PostgreSQL 16.

### Padronização de Status (`CORE-01`)
- **D-02:** Padronizar `PipelineRun.status` para `"completed"` em `tasks.py` e `api/routes.py`, atualizando os testes existentes de `"success"` para `"completed"`.

### Concorrência Multi-Worker & Retry Recovery (`CORE-02`, `CORE-03`)
- **D-03:** Adicionar `reservation_token` (`String(64)`, `nullable=True`) e `lease_expires_at` (`DateTime(timezone=True)`, `nullable=True`) em `SourceVideo` na Migration `003`, implementar seleção atômica via `SELECT ... FOR UPDATE SKIP LOCKED` em `DiscoveryService.select_best_candidate()` (com fallback seguro em SQLite para testes unitários) e retomada de candidatos em estágio intermediário (`analyzing`/`scripted`) vinculados ao `run_id` em retries do Celery.

### API & Limpeza (`CORE-04`)
- **D-04:** Expor `metadata_json` em `ScriptSchema` (`src/viralpanel/api/schemas.py`), adicionar rollbacks explícitos onde necessário e remover dead code residual após `return` em `SupervisionService.process_callback()`.

</decisions>

<canonical_refs>
## Canonical References

- `.planning/ROADMAP.md` — Goal e escopo da Phase 19
- `.planning/REQUIREMENTS.md` — `ASSET-01`, `CORE-01`, `CORE-02`, `CORE-03`, `CORE-04`
- `src/viralpanel/models.py`, `alembic/versions/` — Modelos e migrações `001`/`002`

</canonical_refs>
