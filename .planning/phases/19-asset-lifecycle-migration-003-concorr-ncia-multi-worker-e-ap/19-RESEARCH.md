# Phase 19: Asset Lifecycle (`Migration 003`), Concorrência Multi-Worker e API - Research

**Researched:** 2026-12-02
**Domain:** SQLAlchemy 2.x / Alembic (PostgreSQL 16 + SQLite test fallback), Celery Retry Recovery, FastAPI/Pydantic v2
**Confidence:** HIGH

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **D-01:** Adicionar `Asset.status` (`String(32)`, default `"active"`, `index=True`) e `Asset.purged_at` (`DateTime(timezone=True)`, `nullable=True`) na Migration `003` (preservando `001` e `002` imutáveis), marcando `"purged"` e `purged_at` em `StorageManager.cleanup_old_runs()` com zero schema drift em PostgreSQL 16.
- **D-02:** Padronizar `PipelineRun.status` para `"completed"` em `tasks.py` e `api/routes.py`, atualizando os testes existentes de `"success"` para `"completed"`.
- **D-03:** Adicionar `reservation_token` (`String(64)`, `nullable=True`) e `lease_expires_at` (`DateTime(timezone=True)`, `nullable=True`) em `SourceVideo` na Migration `003`, implementar seleção atômica via `SELECT ... FOR UPDATE SKIP LOCKED` em `DiscoveryService.select_best_candidate()` (com fallback seguro em SQLite para testes unitários) e retomada de candidatos em estágio intermediário (`analyzing`/`scripted`) vinculados ao `run_id` em retries do Celery.
- **D-04:** Expor `metadata_json` em `ScriptSchema` (`src/viralpanel/api/schemas.py`), adicionar rollbacks explícitos onde necessário e remover dead code residual após `return` em `SupervisionService.process_callback()`.

### the agent's Discretion
Nenhuma área de discrição aberta — todas as decisões técnicas da Phase 19 estão travadas em D-01 a D-04.

### Deferred Ideas (OUT OF SCOPE)
Nenhuma.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| ASSET-01 | Adição da coluna `Asset.status` e migração Alembic `003_add_status_to_assets.py` para rastreio de expiração/purga (`"purged"`) em `StorageManager.cleanup_old_runs()` com zero schema drift em PostgreSQL 16. | `models.py:49-60`, `storage.py:32-41`, `alembic/versions/002_add_metadata_json_to_scripts.py` |
| CORE-01 | Padronização canônica de `PipelineRun.status` entre `tasks.py` e `api/routes.py` (`"completed"`). | `tasks.py:323` (`"success"` -> `"completed"`), `api/routes.py:75` (já usa `"completed"`) |
| CORE-02 | Seleção atômica multi-worker via `SELECT ... FOR UPDATE SKIP LOCKED`, leases configuráveis e fencing tokens (`reservation_token`). | `models.py:18-30`, `discovery/service.py:78-85` |
| CORE-03 | Retomada segura de candidatos em estágio intermediário (`analyzing`/`scripted`) vinculados ao `run_id` em retries do Celery. | `tasks.py:130-150`, `discovery/service.py:78-85` |
| CORE-04 | Exposição de `metadata_json` no `ScriptSchema` da API REST, rollbacks explícitos adicionais e remoção de dead code residual em `SupervisionService`. | `api/schemas.py:50-60`, `telegram/service.py:73-108` |
</phase_requirements>

## Summary

A Phase 19 consolida quatro frentes de hardening de produção no ViralPanel sem introduzir novas dependências externas:
1. **Migration `003` e Ciclo de Vida de Assets (`ASSET-01`):** O modelo `Asset` (`src/viralpanel/models.py:49-60`) ganha `status` (`String(32)`, default `"active"`, `index=True`) e `purged_at` (`DateTime(timezone=True)`, `nullable=True`). `StorageManager.cleanup_old_runs()` (`src/viralpanel/storage.py:32-41`) passa a aceitar `db: Session | None = None` para marcar os `Asset`s removidos com `status="purged"` e `purged_at=datetime.now(timezone.utc)`.
2. **Padronização de `PipelineRun.status` (`CORE-01`):** `src/viralpanel/api/routes.py:75` já filtra `PipelineRun.status == "completed"`, enquanto `src/viralpanel/tasks.py:323` ainda grava `run.status = "success"`. A correção alinha `tasks.py` e os testes existentes para `"completed"`.
3. **Concorrência Multi-Worker e Retry Recovery (`CORE-02`, `CORE-03`):** `SourceVideo` ganha `reservation_token` (`String(64)`, `nullable=True`) e `lease_expires_at` (`DateTime(timezone=True)`, `nullable=True`) na mesma Migration `003`. `DiscoveryService.select_best_candidate()` passa a usar `.with_for_update(skip_locked=True)` no PostgreSQL (com fallback seguro em SQLite para testes unitários), grava `reservation_token` e `lease_expires_at`, e suporta retomada de candidatos em estágio intermediário (`analyzing`/`scripted`) vinculados ao `run_id` em retries do Celery.
4. **API & Limpeza (`CORE-04`):** `ScriptSchema` (`src/viralpanel/api/schemas.py:50-60`) passa a expor `metadata_json: Optional[Dict[str, Any]] = None`, e `SupervisionService.process_callback()` (`src/viralpanel/telegram/service.py:73-108`) recebe tratamento explícito de `db.rollback()` em falhas de commit/publicação.

**Primary recommendation:** Implementar a Migration `003` única (`003_add_status_to_assets.py`) cobrindo `assets` (`status`, `purged_at`) e `source_videos` (`reservation_token`, `lease_expires_at`) com `server_default="active"` em `assets.status` para compatibilidade imediata com PostgreSQL 16 e zero schema drift.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Asset lifecycle (`status`, `purged_at`) | Database / Storage | Worker (`StorageManager`) | Persistência de estado no PostgreSQL e limpeza física no filesystem |
| Seleção atômica (`SKIP LOCKED`, leases) | Database / Storage | Worker (`DiscoveryService`) | Lock transacional no PostgreSQL garante exclusividade entre workers Celery |
| Retomada de retries (`run_id`) | Worker (`tasks.py`) | Database / Storage | Orquestração de retry no Celery lê estado intermediário persistido |
| Exposição de `metadata_json` | API / Backend | — | Serialização Pydantic v2 em `ScriptSchema` |

## Standard Stack

Nenhuma biblioteca externa nova é necessária. O projeto já utiliza:
- **SQLAlchemy 2.x** (`Mapped`, `mapped_column`, `select().with_for_update(skip_locked=True)`) `[VERIFIED: src/viralpanel/models.py:4-5]`
- **Alembic** (`op.add_column`, `op.create_index`) `[VERIFIED: alembic/versions/002_add_metadata_json_to_scripts.py:10-22]`
- **Pydantic v2** (`BaseModel`, `ConfigDict(from_attributes=True)`) `[VERIFIED: src/viralpanel/api/schemas.py:5-26]`
- **FastAPI** + **Celery** `[VERIFIED: src/viralpanel/api/routes.py:6, src/viralpanel/tasks.py:7]`

## Architecture Patterns

### Pattern 1: Migration `003` com `server_default` e Zero Schema Drift
**What:** Adicionar colunas `NOT NULL` em tabelas existentes no PostgreSQL 16 exige `server_default` na migração Alembic, além do `default` no ORM.
**When to use:** `Asset.status` (`String(32)`, `nullable=False`, `server_default="active"`).
**Example:**
```python
# alembic/versions/003_add_status_to_assets.py
op.add_column(
    "assets",
    sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
)
op.create_index(op.f("ix_assets_status"), "assets", ["status"], unique=False)
op.add_column(
    "assets",
    sa.Column("purged_at", sa.DateTime(timezone=True), nullable=True),
)
op.add_column(
    "source_videos",
    sa.Column("reservation_token", sa.String(length=64), nullable=True),
)
op.add_column(
    "source_videos",
    sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
)
```

### Pattern 2: Seleção Atômica com Fallback SQLite
**What:** `SELECT ... FOR UPDATE SKIP LOCKED` é suportado nativamente pelo PostgreSQL 16, mas SQLite ignora/não suporta `SKIP LOCKED` da mesma forma em testes unitários.
**When to use:** `DiscoveryService.select_best_candidate(db: Session, ...)`.
**Example:**
```python
dialect_name = db.bind.dialect.name if db.bind is not None else ""
stmt = (
    select(SourceVideo)
    .where(
        (SourceVideo.status == "pending")
        | (
            (SourceVideo.status == "analyzing")
            & (SourceVideo.lease_expires_at.is_not(None))
            & (SourceVideo.lease_expires_at < now)
        ),
        SourceVideo.score > 0.0,
    )
    .order_by(SourceVideo.score.desc())
    .limit(1)
)
if dialect_name == "postgresql":
    stmt = stmt.with_for_update(skip_locked=True)
```

### Anti-Patterns to Avoid
- **Alterar `001` ou `002`:** Quebra bancos já migrados; sempre criar `003`.
- **Assumir `db` obrigatório em `StorageManager.cleanup_old_runs()`:** Chamadores existentes sem `db` devem continuar funcionando (`db: Session | None = None`).

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Row-level locking distribuído | Tabela customizada de locks ou Redis lock por vídeo | `select(...).with_for_update(skip_locked=True)` | Transacional, atômico e liberado automaticamente em rollback/commit |
| Serialização ORM -> JSON | Conversão manual de dict | `ScriptSchema` com `ConfigDict(from_attributes=True)` | Já padrão em `src/viralpanel/api/schemas.py` |

## Common Pitfalls

### Pitfall 1: Schema Drift entre `models.py` e `003`
**What goes wrong:** `Asset.status` com `index=True` no `models.py` sem `op.create_index` na migração causa drift detectado pelo Alembic.
**How to avoid:** Criar explicitamente `ix_assets_status` em `upgrade()` e remover em `downgrade()`.

### Pitfall 2: Retries do Celery criando novo `SourceVideo` ou travando no próprio lease
**What goes wrong:** Em `tasks.py`, um retry pode tentar selecionar outro vídeo enquanto o vídeo anterior ficou preso em `analyzing` ou `scripted`.
**How to avoid:** Antes de selecionar um novo candidato `pending`, verificar se já existe `SourceVideo` vinculado ao `run_id` (via `reservation_token` ou `run.run_metadata["selected_video_id"]`) em estágio intermediário (`analyzing`/`scripted`).

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest (`.venv\Scripts\pytest.exe`) |
| Config file | `pyproject.toml` |
| Quick run command | `.venv\Scripts\pytest.exe -q tests/test_migrations.py tests/test_models.py tests/test_storage.py tests/test_discovery_service.py tests/test_celery_tasks.py tests/test_api.py --tb=short` |
| Full suite command | `.venv\Scripts\pytest.exe -q --tb=short` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| ASSET-01 | Migration `003` aplica/reverte sem drift; `cleanup_old_runs` marca `status="purged"` e `purged_at` | unit | `.venv\Scripts\pytest.exe -q tests/test_migrations.py tests/test_storage.py` | ✅ |
| CORE-01 | `PipelineRun.status == "completed"` em `tasks.py` e `/stats` | unit | `.venv\Scripts\pytest.exe -q tests/test_celery_tasks.py tests/test_api.py` | ✅ |
| CORE-02 | `select_best_candidate` grava `reservation_token` e `lease_expires_at` e usa `skip_locked` no PostgreSQL | unit | `.venv\Scripts\pytest.exe -q tests/test_discovery_service.py` | ✅ |
| CORE-03 | Retry do Celery retoma candidato em `analyzing`/`scripted` pelo `run_id` | unit | `.venv\Scripts\pytest.exe -q tests/test_celery_tasks.py` | ✅ |
| CORE-04 | `ScriptSchema` expõe `metadata_json`; `SupervisionService.process_callback` sem dead code e com rollback | unit | `.venv\Scripts\pytest.exe -q tests/test_api.py tests/test_telegram_approval.py` | ✅ |

### Sampling Rate
- **Per task commit:** Quick run command
- **Per wave merge:** Full suite command
- **Phase gate:** Full suite green before `/gsd-verify-work`

### Wave 0 Gaps
None — existing test infrastructure covers all phase requirements.

## Security Domain

### Applicable ASVS Categories
| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V4 Access Control | no | Endpoints internos REST |
| V5 Input Validation | yes | Pydantic v2 (`ScriptSchema`, `ConfigDict(from_attributes=True)`) |
| V6 Cryptography | no | `uuid.uuid4().hex` usado apenas como fencing token (`reservation_token`) |

### Known Threat Patterns for Stack
| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Race condition multi-worker | Tampering / DoS | `SELECT ... FOR UPDATE SKIP LOCKED` + `lease_expires_at` |
| Path traversal em `StorageManager` | Tampering | `_safe()` já valida `is_relative_to(self.base_dir)` `[VERIFIED: src/viralpanel/storage.py:16-20]` |

## Sources

### Primary (HIGH confidence)
- `src/viralpanel/models.py:18-86` — Definições atuais de `SourceVideo`, `Script`, `Asset`, `PipelineRun`
- `src/viralpanel/storage.py:32-41` — Implementação atual de `StorageManager.cleanup_old_runs()`
- `src/viralpanel/discovery/service.py:78-85` — Implementação atual de `DiscoveryService.select_best_candidate()`
- `src/viralpanel/tasks.py:305-345` — Fluxo de `trigger_daily_pipeline` e `run.status = "success"`
- `src/viralpanel/api/schemas.py:50-60` — `ScriptSchema` sem `metadata_json`
- `src/viralpanel/api/routes.py:73-78` — `get_stats` filtrando `PipelineRun.status == "completed"`
- `src/viralpanel/telegram/service.py:73-108` — `SupervisionService.process_callback()`
- `alembic/versions/002_add_metadata_json_to_scripts.py:1-27` — Padrão Alembic do projeto

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — zero novos pacotes, tudo verificado no repo
- Architecture: HIGH — decisões travadas em `19-CONTEXT.md` e código-fonte lido
- Pitfalls: HIGH — schema drift e retry recovery mapeados diretamente no código

**Research date:** 2026-12-02
**Valid until:** 2027-01-01
