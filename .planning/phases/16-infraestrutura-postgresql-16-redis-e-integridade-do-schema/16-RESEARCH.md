# Phase 16: Infraestrutura PostgreSQL 16, Redis e Integridade do Schema - Research

**Researched:** 2026-12-01
**Domain:** Provisionamento Docker Compose (PostgreSQL 16 + Redis 7 no Windows), Alembic Schema Integrity e Conectividade Runtime (`SessionLocal` + `IdempotencyManager`)
**Confidence:** HIGH

## Summary

A Phase 16 é uma fase **puramente operacional e de verificação** para colocar PostgreSQL 16 e Redis 7 em execução real no host Windows via Docker Desktop + Docker Compose, aplicar as migrações Alembic existentes até `002 (head)` no banco alvo (`viralpanel`), comprovar zero schema drift via `compare_metadata()` contra `Base.metadata` e validar a conectividade real de `SessionLocal` e `IdempotencyManager` sem `sqlite://` nem `fakeredis`. Todo o código de aplicação (`src/viralpanel/`), modelos ORM (`models.py`), ambiente Alembic (`alembic/env.py`, revisões `001` e `002`) e suíte de migração (`tests/test_migrations.py`) já está implementado e validado em SQLite e CI.

A investigação do ambiente local revelou um ponto crítico de partida: o CLI do Docker (`Docker 29.9.1`, `Docker Compose v5.6.0`) e o executável do Docker Desktop estão instalados, mas **o daemon do Docker Desktop está parado neste momento** (`npipe:////./pipe/dockerDesktopLinuxEngine` indisponível). As portas `5432` e `6379` no host Windows estão livres, a virtualenv `.venv` possui todas as bibliotecas necessárias (`sqlalchemy==2.1.8`, `psycopg2==2.9.13`, `alembic==1.20.1`, `redis==8.1.0`, `pytest==9.2.0`), e o arquivo `.env` já está estruturalmente alinhado com `docker-compose.yml` e `src/viralpanel/config.py`.

**Primary recommendation:** Iniciar o Docker Desktop no Windows aguardando prontidão do daemon, subir seletivamente apenas `docker compose up -d postgres redis` (evitando o build pesado de `celery_worker`/`celery_beat`), aplicar `alembic upgrade head` no banco `viralpanel` a partir da raiz do repositório, comprovar `002 (head)` + `compare_metadata() == []` no banco real e executar sondas de leitura/lock real com `SessionLocal` e `IdempotencyManager` — além de rodar `test_postgres_real_migration_and_strict_zero_drift` contra um banco isolado `viralpanel_test` no mesmo contêiner PostgreSQL 16.

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| INFRA-01 | PostgreSQL 16 e Redis operacionais localmente via Docker Compose (`docker-compose.yml`), com migrações Alembic aplicadas até `002 (head)` e zero schema drift verificado via `compare_metadata()` contra `Base.metadata`. | `docker-compose.yml` define `postgres:16-alpine` (porta `5432`) e `redis:7-alpine` (porta `6379`) com healthchecks nativos; `alembic/env.py` lê `get_settings().database_url` (`.env`) e `002_add_metadata_json_to_scripts.py` é o `head` atual (`revision = "002"`, `down_revision = "001"`). `compare_metadata(mc, Base.metadata)` exige retorno `[]` no PostgreSQL 16 após importação explícita de `viralpanel.models`. |
| INFRA-02 | Orquestrador do pipeline operando contra sessão real PostgreSQL 16 e lock distribuído real Redis (`IdempotencyManager`), sem substituição por `sqlite://` ou `fakeredis`. | `tasks.py` consome `SessionLocal` (`database.py`) e `IdempotencyManager` (`idempotency.py`) por padrão quando `session_factory` e `locker` não são injetados. `SessionLocal` conecta via `postgresql+psycopg2://` com `pool_pre_ping=True`, e `IdempotencyManager()` instancia `redis.Redis.from_url(get_settings().redis_url)` executando `SET NX EX` real no Redis 7. |
</phase_requirements>

## Project Constraints (from AGENTS.md & Scope)

Diretivas extraídas de `AGENTS.md` e das restrições explícitas da Phase 16:

- **Tech Stack obrigatório:** Python 3.12+ (`.venv` local executando Python 3.14.7; `pyproject.toml` requer `>=3.12`), PostgreSQL 16 (`postgres:16-alpine`), Redis (`redis:7-alpine`), Docker Compose, SQLAlchemy 2.x, Alembic.
- **Imutabilidade de código nesta fase:** Não modificar arquivos de código-fonte (`src/`, `tests/`, `alembic/`) durante a Phase 16.
- **Migração 003 / `Asset.status` (`F-08`):** Explicitamente **ADIADA** para `v1.3+`. O `head` do Alembic deve permanecer estritamente em `002`.
- **Segurança de credenciais (`.env`):** Nunca imprimir valores secretos do `.env` ou strings de conexão com senha em logs, relatórios ou saídas de comando.
- **Sem publicação social e sem substituição por mocks em runtime:** `PIPELINE_MOCK_MODE` permanece `false` (default em `config.py`).

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Provisionamento PostgreSQL 16 & Redis 7 | Infraestrutura / Docker Compose | Host Windows (Docker Desktop) | `docker-compose.yml` gerencia ciclo de vida, volumes (`postgres_data`, `redis_data`), rede (`viralpanel_net`) e healthchecks dos serviços stateful. |
| Migrações de Schema (`001` -> `002`) | Database / Alembic CLI | Runtime ORM (`Base.metadata`) | `alembic/env.py` aplica DDL versionado no PostgreSQL 16; `models.py` define `Base.metadata` usado por `compare_metadata()`. |
| Sessões Transacionais (`SessionLocal`) | API / Backend (`database.py`) | Database (`postgres:16-alpine`) | `SessionLocal` encapsula pool SQLAlchemy (`pool_pre_ping=True`) consumido por `tasks.py` e FastAPI `get_db_session`. |
| Lock Distribuído (`IdempotencyManager`) | API / Backend (`idempotency.py`) | Cache / Lock (`redis:7-alpine`) | `IdempotencyManager` usa `redis.Redis.from_url` com `SET ... NX EX` atômico sobre a instância Redis real. |

## Standard Stack

Todos os pacotes Python já estão instalados na virtualenv `.venv` e declarados em `pyproject.toml`; **nenhum pacote externo novo deve ser instalado na Phase 16** (portanto, `Package Legitimacy Audit` não se aplica a novas instalações).

### Core (Runtime & Infraestrutura Verificada)

| Component | Version (Verificada) | Purpose | Why Standard |
|-----------|----------------------|---------|--------------|
| `postgres:16-alpine` | PostgreSQL 16 (`docker-compose.yml:3`) | Banco relacional principal (`viralpanel`) e isolado (`viralpanel_test`) | Definido em `docker-compose.yml` e alinhado ao serviço CI `.github/workflows/ci.yml` (`postgres:16`) `[VERIFIED: docker-compose.yml:2-17]` |
| `redis:7-alpine` | Redis 7 (`docker-compose.yml:20`) | Broker/backend Celery e lock distribuído (`IdempotencyManager`) | Definido em `docker-compose.yml` com healthcheck `redis-cli ping` `[VERIFIED: docker-compose.yml:19-30]` |
| `SQLAlchemy` | `2.1.8` (`.venv`) | Engine `psycopg2`, `SessionLocal`, ORM `DeclarativeBase` | Já declarado em `pyproject.toml:11` (`sqlalchemy>=2.0.0`) `[VERIFIED: .venv probe]` |
| `psycopg2-binary` | `2.9.13` (`.venv`) | Driver PostgreSQL síncrono para SQLAlchemy e Alembic | Declarado em `pyproject.toml:12` e usado em `database_url` (`postgresql+psycopg2://`) `[VERIFIED: .venv probe]` |
| `alembic` | `1.20.1` (`.venv`) | Migrações incrementais (`001` -> `002`) e `compare_metadata()` | Declarado em `pyproject.toml:13` e configurado em `alembic/env.py` `[VERIFIED: .venv probe]` |
| `redis` (redis-py) | `8.1.0` (`.venv`) | Cliente Redis para `IdempotencyManager` e `/api/health` | Declarado em `pyproject.toml:15` (`redis>=5.0.0`) `[VERIFIED: .venv probe]` |
| `Docker` / `Compose` | `29.9.1` / `v5.6.0` | Orquestração local dos contêineres `postgres` e `redis` | Instalado no host Windows `[VERIFIED: docker --version]` |

**Installation:** Nenhuma instalação necessária. Utilizar exclusivamente `.venv\Scripts\python.exe`, `.venv\Scripts\alembic.exe` e `.venv\Scripts\pytest.exe`.

## Package Legitimacy Audit

> **Não aplicável para novas instalações:** A Phase 16 não adiciona dependências externas em `pyproject.toml` nem instala novos pacotes via `pip`. Todas as dependências listadas em `Standard Stack` já estão resolvidas em `pyproject.toml` e instaladas em `.venv`.

## Architecture Patterns

### System Architecture Diagram

```mermaid
flowchart LR
    Host["Host Windows (.venv / PowerShell)"] -->|"alembic upgrade head / compare_metadata()"| EnvPy["alembic/env.py -> get_settings().database_url"]
    Host -->|"Runtime / Health / E2E"| Tasks["tasks.py & api/routes.py"]
    Tasks -->|"SessionLocal (pool_pre_ping=True)"| PG["Container postgres:16-alpine (:5432 / DB: viralpanel)"]
    Tasks -->|"IdempotencyManager (SET NX EX)"| Redis["Container redis:7-alpine (:6379 / DB: 0)"]
    EnvPy -->|"postgresql+psycopg2://localhost:5432/viralpanel"| PG
    PytestPG["pytest tests/test_migrations.py (TEST_DATABASE_URL)"] -->|"Isolamento estrito"| PGTest["DB: viralpanel_test (mesmo Postgres 16)"]
```

### Estado Real dos Arquivos-Chave (Verificado na Sessão)

1. **`docker-compose.yml`** `[VERIFIED: docker-compose.yml:1-63]`:
   - Serviço `postgres`: `image: postgres:16-alpine`, `POSTGRES_USER: ${POSTGRES_USER:-viraluser}`, `POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:-viralpass}`, `POSTGRES_DB: ${POSTGRES_DB:-viralpanel}`, porta `"${POSTGRES_PORT:-5432}:5432"`, volume `postgres_data:/var/lib/postgresql/data`, healthcheck `pg_isready -U $${POSTGRES_USER:-viraluser} -d $${POSTGRES_DB:-viralpanel}`.
   - Serviço `redis`: `image: redis:7-alpine`, porta `"${REDIS_PORT:-6379}:6379"`, volume `redis_data:/data`, healthcheck `["CMD", "redis-cli", "ping"]`.
   - Serviços `celery_worker` e `celery_beat`: possuem `build: .` (que executa `Dockerfile` com `playwright install --with-deps chromium`). **Não devem ser subidos na Phase 16.**
2. **Alinhamento estrutural de `.env`** `[VERIFIED: .env structural probe]`:
   - Chaves presentes e preenchidas: `DATABASE_URL`, `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`, `STORAGE_DIR`, `TIMEZONE`, `LOG_LEVEL`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `AVATAR_IMAGE_PATH`.
   - `DATABASE_URL` usa esquema `postgresql+psycopg2`, host `localhost`, porta `5432`, banco `/viralpanel`, e credenciais idênticas a `POSTGRES_USER`, `POSTGRES_PASSWORD` e `POSTGRES_DB`.
   - `REDIS_URL` usa esquema `redis`, host `localhost`, porta `6379`, db `/0`; `CELERY_BROKER_URL == REDIS_URL` e `CELERY_RESULT_BACKEND == REDIS_URL`.
   - `POSTGRES_PORT` e `REDIS_PORT` não estão em `.env` (portanto `docker-compose.yml` usa os defaults `5432` e `6379`).
   - `PIPELINE_MOCK_MODE` não está em `.env`, assumindo o default `pipeline_mock_mode: bool = False` de `Settings` (`src/viralpanel/config.py:27`).
3. **Cadeia Alembic e ORM**:
   - `alembic/versions/001_initial_schema.py:9-10`: `revision = "001"`, `down_revision = None`. Cria 5 tabelas: `"source_videos"`, `"scripts"`, `"assets"`, `"publications"`, `"runs"`.
   - `alembic/versions/002_add_metadata_json_to_scripts.py:14-15,22`: `revision: str = "002"`, `down_revision: Union[str, None] = "001"`. Adiciona `sa.Column("metadata_json", sa.JSON(), nullable=True)` na tabela `"scripts"`.
   - `alembic/env.py:6-18,21-29`: Importa `from viralpanel import models`, define `target_metadata = Base.metadata`, resolve `url = context.config.get_main_option("sqlalchemy.url") or get_settings().database_url`, e habilita `compare_type=True`.
   - `src/viralpanel/models.py:18-86`: Define `SourceVideo`, `Script` (incluindo `metadata_json: Mapped[dict | None] = mapped_column(JSON, default=dict)`), `Asset`, `Publication`, `PipelineRun`.

### Pattern 1: Subida Seletiva e Determinística no Windows PowerShell
**What:** Garantir daemon Docker Desktop ativo antes de invocar `docker compose up -d --wait postgres redis`, evitando build desnecessário de `celery_worker`/`celery_beat`.
**When to use:** Primeira etapa do plano da Phase 16.
**Example (padrão comprovado em `.planning/quick/261120-2u1-validate-postgres16-zero-drift/run_validation.ps1:5-27`):**
```powershell
$dockerProc = Get-Process "Docker Desktop" -ErrorAction SilentlyContinue
if (-not $dockerProc) {
    Start-Process "C:\Users\Windows Lite BR\AppData\Local\Programs\DockerDesktop\Docker Desktop.exe" `
        -WorkingDirectory "C:\Users\Windows Lite BR\AppData\Local\Programs\DockerDesktop"
}
for ($i = 0; $i -lt 60; $i++) {
    $null = docker info 2>&1
    if ($LASTEXITCODE -eq 0) { break }
    Start-Sleep -Seconds 2
}
docker compose up -d --wait postgres redis
docker compose ps postgres redis
```

### Pattern 2: Aplicação Idempotente de Migrações e Verificação `compare_metadata()`
**What:** Executar Alembic a partir da raiz do repositório para garantir leitura de `.env` por `Settings`, levar o banco `viralpanel` para `002 (head)` e rodar `compare_metadata()` diretamente contra o `engine` do PostgreSQL 16 (sem filtros allowlist de SQLite).
**When to use:** Validação do critério `INFRA-01`.
**Example:**
```powershell
.venv\Scripts\alembic.exe upgrade head
.venv\Scripts\alembic.exe current
.venv\Scripts\python.exe -c "
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from viralpanel import models  # noqa: F401
from viralpanel.database import Base, engine
with engine.connect() as conn:
    diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == [], f'Drift detected: {diff}'
    print('COMPARE_METADATA_OK: diff=[]')
"
```

### Pattern 3: Sondagem Real de `SessionLocal`, `IdempotencyManager` e `/api/health` sem Poluir Dados
**What:** Testar transação real no PostgreSQL 16 (leitura de versão/catálogo + insert/flush/rollback de `PipelineRun`), ciclo completo `acquire_lock` -> bloqueio duplicado -> TTL -> `release_lock` -> reaquisição no Redis 7 real com limpeza no `finally`, e endpoint `/api/health` da FastAPI sem overrides.
**When to use:** Validação do critério `INFRA-02`.

### Anti-Patterns to Avoid
- **Rodar `docker compose up -d` sem nomes de serviço:** Tentará compilar `Dockerfile` (`celery_worker`/`celery_beat`), baixando Playwright + Chromium e expondo falhas de build fora do escopo da Phase 16.
- **Rodar `test_postgres_real_migration_and_strict_zero_drift` apontando `TEST_DATABASE_URL` para `viralpanel`:** Será bloqueado por segurança em `tests/test_migrations.py:52-56` (que exige estritamente `viralpanel_test`) — e nunca se deve rodar `downgrade base` destrutivo no banco runtime `viralpanel`.
- **Importar `Base.metadata` sem importar `viralpanel.models`:** Resultará em `Base.metadata.tables` vazio, fazendo `compare_metadata()` falsamente acusar remoção de todas as tabelas ou falhar na comparação.
- **Executar `alembic` fora da raiz do repositório:** `SettingsConfigDict(env_file=".env")` usa caminho relativo; fora da raiz, `.env` não será lido.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Orquestração de Postgres 16 e Redis 7 | `docker run` avulso com flags manuais para runtime | `docker compose up -d --wait postgres redis` (`docker-compose.yml`) | Mantém nomes de serviço, portas, volumes persistentes e healthchecks alinhados ao projeto. |
| Detecção de schema drift | Comparação manual de colunas via `information_schema` | `alembic.autogenerate.compare_metadata(mc, Base.metadata)` | Compara colunas, nulabilidade, tipos (`compare_type=True` em `env.py`), FKs, índices e constraints. |
| Teste destrutivo de ciclo `base -> head` | Script ad-hoc de `DROP TABLE` no banco `viralpanel` | `tests/test_migrations.py::test_postgres_real_migration_and_strict_zero_drift` com `viralpanel_test` | Possui guardas fail-closed que impedem destruição acidental de bancos errados. |
| Lock distribuído Redis | Chave manual sem `NX`/`EX` ou `fakeredis` | `viralpanel.idempotency.IdempotencyManager` | Já encapsula `SET viralpanel:lock:<key> "1" NX EX <ttl>` atômico sobre `redis.Redis.from_url`. |

## Common Pitfalls

### Pitfall 1: Daemon Docker Desktop Desligado no Host Windows
**What goes wrong:** `docker compose up -d` falha imediatamente com `open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified`.
**Why it happens:** Comprovado nesta sessão: o serviço/processo `Docker Desktop` não inicia automaticamente em todas as sessões de trabalho no host Windows.
**How to avoid:** A Task 1 do plano deve verificar/iniciar `C:\Users\Windows Lite BR\AppData\Local\Programs\DockerDesktop\Docker Desktop.exe` e aguardar `docker info` retornar exit code `0` antes de qualquer comando `docker compose`.
**Warning signs:** `Get-Process "Docker Desktop"` retorna vazio ou `docker info` retorna erro de pipe `dockerDesktopLinuxEngine`.

### Pitfall 2: Credenciais Obsoletas em Volume `postgres_data` Pré-existente
**What goes wrong:** O contêiner `postgres` sobe saudável (`pg_isready` sem senha ou com user default), mas conexões `psycopg2` pelo host falham com `FATAL: password authentication failed for user "..."`.
**Why it happens:** A imagem oficial `postgres:16-alpine` só aplica `POSTGRES_USER`, `POSTGRES_PASSWORD` e `POSTGRES_DB` quando `/var/lib/postgresql/data` está vazio. Se um volume Docker `viralpanel_postgres_data` já existia de uma execução anterior com outra senha, o Postgres ignora as variáveis atuais do `.env`.
**How to avoid:** Logo após `docker compose up -d --wait postgres redis`, testar autenticação real via `SessionLocal` e `docker compose exec -T postgres psql -U $POSTGRES_USER -d $POSTGRES_DB -c "SELECT 1;"`. Só resetar volume explicitamente com aprovação se houver conflito comprovado de credencial em volume antigo vazio de dados relevantes.
**Warning signs:** `docker compose ps` mostra `healthy`, mas `psycopg2.OperationalError: password authentication failed` ocorre ao rodar `alembic current`.

### Pitfall 3: Atraso no Relay Loopback do Host Windows após `healthy`
**What goes wrong:** Imediatamente após `pg_isready` interno passar no contêiner, a primeira conexão TCP em `localhost:5432` ou `localhost:6379` no host Windows recebe `ConnectionRefusedError` ou timeout breve.
**Why it happens:** O backend WSL2 do Docker Desktop leva alguns instantes para estabilizar o port-forwarding para o host Windows; além disso, `localhost` no Windows pode tentar IPv6 (`::1`) antes de IPv4 (`127.0.0.1`).
**How to avoid:** Usar `docker compose up -d --wait` combinado com loop curto de retry/sonda TCP+protocolo a partir de `.venv\Scripts\python.exe` antes de disparar `alembic` e `pytest` (mesma prática de `run_validation.ps1:88-126`).
**Warning signs:** Erro intermitente `connection to server at "localhost" (::1), port 5432 failed: Connection refused` nos primeiros segundos após subida do contêiner.

### Pitfall 4: `get_settings()` com `@lru_cache` e `SessionLocal` Bound no Import
**What goes wrong:** Mudanças em variáveis de ambiente (`os.environ["DATABASE_URL"] = ...`) no mesmo processo Python não alteram `SessionLocal` ou `engine`.
**Why it happens:** `src/viralpanel/database.py:6-9` executa `settings = get_settings()` e `create_engine(settings.database_url, ...)` no momento do import do módulo, e `get_settings()` usa `@lru_cache` (`src/viralpanel/config.py:41-43`).
**How to avoid:** Executar cada verificação de runtime em um processo `.venv\Scripts\python.exe` limpo a partir da raiz do repositório onde `.env` reside.
**Warning signs:** Código parece ignorar `DATABASE_URL` alterado dinamicamente em runtime no mesmo processo.

### Pitfall 5: `DeprecationWarning` do `alembic.ini` (`path_separator`)
**What goes wrong:** `alembic` e `pytest tests/test_migrations.py` emitem `DeprecationWarning: No path_separator found in configuration; falling back to legacy splitting...`.
**Why it happens:** `alembic.ini:3` define `prepend_sys_path = src` sem `path_separator = os` na versão `alembic 1.20.1`.
**How to avoid:** É apenas um aviso não bloqueante e não indica erro de schema; documentar como comportamento esperado já que `alembic.ini` / código-fonte não precisam ser alterados na Phase 16.
**Warning signs:** Presença de `2 warnings` ou `12 warnings` no sumário do `pytest` com saída `PASSED`.

## Code Examples

### Sonda Combinada de Conectividade Real (`SessionLocal` + `IdempotencyManager` + `compare_metadata` + `/api/health`)

```python
# Executar via: .venv\Scripts\python.exe - (a partir da raiz do repositório)
import uuid
from fastapi.testclient import TestClient
from sqlalchemy import text
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from viralpanel import models  # noqa: F401
from viralpanel.api.app import app
from viralpanel.database import Base, SessionLocal, engine
from viralpanel.idempotency import IdempotencyManager
from viralpanel.models import PipelineRun

# 1. Validar Engine e Dialect reais (sem sqlite://)
assert engine.dialect.name == "postgresql", f"Dialect inesperado: {engine.dialect.name}"
assert engine.dialect.driver == "psycopg2", f"Driver inesperado: {engine.dialect.driver}"

# 2. Validar Alembic revision == 002 e compare_metadata() == [] no PostgreSQL 16
with engine.connect() as conn:
    mc = MigrationContext.configure(conn)
    rev = mc.get_current_revision()
    assert rev == "002", f"Revisao Alembic esperada '002', obtida '{rev}'"
    diff = compare_metadata(mc, Base.metadata)
    assert diff == [], f"Schema drift detectado: {diff}"

# 3. Validar SessionLocal real (leitura catalogo + insert/flush/rollback sem sujar tabela runs)
with SessionLocal() as db:
    db_name, pg_ver = db.execute(text("SELECT current_database(), version()")).one()
    assert db_name == "viralpanel"
    assert "PostgreSQL 16" in pg_ver
    probe_run = PipelineRun(id=str(uuid.uuid4()), stage="infra_probe", status="running")
    db.add(probe_run)
    db.flush()
    assert db.get(PipelineRun, probe_run.id) is not None
    db.rollback()

# 4. Validar IdempotencyManager real (sem fakeredis)
mgr = IdempotencyManager()
assert mgr.client.__class__.__module__.startswith("redis."), f"Cliente inesperado: {type(mgr.client)}"
assert mgr.client.ping() is True
redis_ver = mgr.client.info("server").get("redis_version", "")
assert redis_ver.startswith("7."), f"Versao Redis inesperada: {redis_ver}"

probe_key = f"infra-probe-{uuid.uuid4().hex}"
try:
    assert mgr.acquire_lock(probe_key, ttl_seconds=30) is True
    assert mgr.acquire_lock(probe_key, ttl_seconds=30) is False
    ttl = mgr.client.ttl(mgr.prefix + probe_key)
    assert 0 < ttl <= 30
    mgr.release_lock(probe_key)
    assert mgr.client.exists(mgr.prefix + probe_key) == 0
    assert mgr.acquire_lock(probe_key, ttl_seconds=30) is True
finally:
    mgr.release_lock(probe_key)

# 5. Validar /api/health real (sem dependency_overrides)
with TestClient(app) as client:
    resp = client.get("/api/health")
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["status"] == "healthy", payload
    assert payload["database"] == "connected", payload
    assert payload["redis"] == "connected", payload

print("INFRA_REAL_PROBE_OK", db_name, pg_ver.split(",")[0], f"redis={redis_ver}")
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Validação local apenas em SQLite / `fakeredis` (Phases 1–15) | Docker Compose `postgres:16-alpine` + `redis:7-alpine` ativos no host Windows para execução real | Milestone v1.2 (Phase 16) | Habilita execução real ponta a ponta nas Phases 17 e 18 sem mocks de persistência/lock. |
| Validação PostgreSQL 16 apenas em contêiner descartável efêmero (`261120-2u1`, porta `5433`) ou CI | Serviços persistentes na porta padrão (`5432` e `6379`) via `docker-compose.yml` com schema `002 (head)` aplicado em `viralpanel` | Phase 16 | Mantém ambiente operacional pronto e consistente para `tasks.py` e FastAPI. |

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Docker Desktop no host Windows inicia normalmente ao chamar `Docker Desktop.exe` e o backend WSL2 expõe `localhost:5432` e `localhost:6379` sem bloqueio de firewall/Hyper-V. | Architecture Patterns / Common Pitfalls | Se houver erro no WSL2 ou permissão do Docker Desktop, será necessário diagnóstico manual pelo usuário antes de prosseguir com `docker compose up`. |
| A2 | Eventuais volumes Docker pré-existentes (`postgres_data` / `redis_data`) não possuem credenciais conflitantes com as definidas em `.env`. | Common Pitfalls (Pitfall 2) | Se `postgres_data` existir de outra instalação com senha distinta, `SessionLocal` e `alembic` receberão erro de autenticação até que o volume obsoleto seja reconciliado ou recriado com aprovação. |

## Open Questions

1. **Execução de `test_postgres_real_migration_and_strict_zero_drift` contra `viralpanel_test` no contêiner Compose vs contêiner efêmero**
   - What we know: `docker-compose.yml` inicializa apenas o banco `viralpanel` (`POSTGRES_DB`), enquanto `tests/test_migrations.py` exige obrigatoriamente o banco `viralpanel_test` para rodar o round-trip destrutivo `downgrade base -> upgrade head`.
   - What's unclear: Se o plano deve criar `viralpanel_test` dentro do contêiner `postgres` do Compose (`CREATE DATABASE viralpanel_test;`) para permitir rodar `pytest -vv tests/test_migrations.py` com zero skips, ou manter `viralpanel_test` efêmero na porta `5433`.
   - Recommendation: Criar o banco isolado `viralpanel_test` dentro do próprio contêiner `postgres:16-alpine` do Compose (`docker compose exec -T postgres psql -U $POSTGRES_USER -d postgres -c "CREATE DATABASE viralpanel_test;"` quando não existir), executar `tests/test_migrations.py` com `TEST_DATABASE_URL` apontando para `viralpanel_test` (removendo as env vars em `finally`), e manter `viralpanel` intocado em `002 (head)`.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Docker CLI & Compose | `INFRA-01` | ✓ | `29.9.1` / `v5.6.0` | — |
| Docker Desktop GUI/Daemon | `INFRA-01` | ✓ (instalado, **daemon parado**) | `Docker Desktop.exe` presente | Iniciar via `Start-Process` e aguardar `docker info` |
| Portas TCP `5432`, `6379` | `INFRA-01`, `INFRA-02` | ✓ (livres) | — | — |
| Python `.venv` | `INFRA-01`, `INFRA-02` | ✓ | `3.14.7` (`pytest 9.2.0`, `alembic 1.20.1`, `sqlalchemy 2.1.8`, `psycopg2 2.9.13`, `redis 8.1.0`) | — |
| Arquivo `.env` | `INFRA-01`, `INFRA-02` | ✓ (alinhado estruturalmente) | — | — |
| Imagens `postgres:16-alpine` / `redis:7-alpine` | `INFRA-01` | A verificar após startup do daemon Docker | — | `docker compose pull postgres redis` após daemon ativo |

**Missing dependencies with no fallback:**
- Nenhuma dependência ausente sem fallback — o único pré-requisito operacional inativo é o daemon do Docker Desktop, cujo binário está presente no caminho padrão observado em `run_validation.ps1`.

## Validation Architecture

> Habilitado (`workflow.nyquist_validation: true` em `.planning/config.json`). Todos os comandos abaixo são compatíveis com **Windows PowerShell** a partir da raiz do repositório.

### Test Framework
| Property | Value |
|----------|-------|
| Framework | `pytest 9.2.0` (`.venv\Scripts\pytest.exe`) + sondas `.venv\Scripts\python.exe` + `.venv\Scripts\alembic.exe` |
| Config file | `pyproject.toml` (`pythonpath = ["src", "."]`, `testpaths = ["tests"]`) |
| Quick run command | `.venv\Scripts\pytest.exe -vv tests/test_infra.py tests/test_idempotency.py tests/test_migrations.py` |
| Full suite command | `.venv\Scripts\pytest.exe -q` |

### Baseline Observado Antes da Execução da Phase 16
- `.venv\Scripts\pytest.exe -vv tests/test_infra.py tests/test_idempotency.py tests/test_migrations.py`: **`12 passed, 1 skipped, 12 warnings in 2.89s`** (o único skip é `test_postgres_real_migration_and_strict_zero_drift`, por ausência intencional de `TEST_DATABASE_URL` no ambiente baseline).

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command (PowerShell) | File Exists? |
|--------|----------|-----------|--------------------------------|-------------|
| INFRA-01 | Containers `postgres:16-alpine` (5432) e `redis:7-alpine` (6379) saudáveis via Compose | smoke / infra | `docker compose ps --format json postgres redis` (status `running`, health `healthy`) | ✅ `docker-compose.yml` |
| INFRA-01 | Schema `viralpanel` aplicado até `002 (head)` | integration | `.venv\Scripts\alembic.exe current` (saída contém `002 (head)`) | ✅ `alembic/versions/002_add_metadata_json_to_scripts.py` |
| INFRA-01 | Zero schema drift em `viralpanel` (`compare_metadata() == []`) | integration | `.venv\Scripts\python.exe -c "from alembic.autogenerate import compare_metadata; from alembic.migration import MigrationContext; from viralpanel import models; from viralpanel.database import Base, engine; conn=engine.connect(); diff=compare_metadata(MigrationContext.configure(conn), Base.metadata); conn.close(); assert diff==[], diff; print('ZERO_DRIFT_OK')"` | ✅ `src/viralpanel/models.py` |
| INFRA-01 | Ciclo destrutivo PostgreSQL 16 (`base -> head`) e `diff == []` em `viralpanel_test` | integration | `$env:TEST_DATABASE_URL=...; $env:ALLOW_DESTRUCTIVE_TEST_DATABASE='true'; .venv\Scripts\pytest.exe -vv tests/test_migrations.py` (`10 passed, 0 skipped`) | ✅ `tests/test_migrations.py` |
| INFRA-02 | `SessionLocal` operando contra PostgreSQL 16 real (sem `sqlite://`) e `IdempotencyManager` contra Redis 7 real (sem `fakeredis`) + `/api/health` | integration / smoke | Script de sonda Python (seção `Code Examples`) executado via `.venv\Scripts\python.exe` + `.venv\Scripts\pytest.exe -q` | ⚠️ Sonda inline / script PowerShell na execução (sem alterar `tests/`, respeitando restrição da Phase 16) |

### Sampling Rate
- **Per task commit / milestone step:** Executar verificação específica da tarefa (`docker compose ps`, `alembic current`, sonda `compare_metadata` + `SessionLocal` + `IdempotencyManager`).
- **Phase gate:** `test_migrations.py` com `10 passed, 0 skipped` (usando `viralpanel_test` isolado + cleanup das env vars) + sonda real `SessionLocal`/`IdempotencyManager`/`/api/health` verde + `.venv\Scripts\pytest.exe -q` completo verde antes de `/gsd-verify-work`.

### Wave 0 Gaps
- **Nenhuma criação ou edição de arquivos em `tests/` necessária para cumprir a Phase 16** (conforme restrição de imutabilidade de `src/`, `tests/` e `alembic/` nesta fase). A cobertura de `INFRA-02` contra serviços reais é obtida via execução automatizada da sonda Python em `.venv\Scripts\python.exe` (ver `Code Examples`) somada aos testes unitários existentes em `tests/test_infra.py`, `tests/test_idempotency.py`, `tests/test_celery_tasks.py` e `tests/test_api.py`. *(Observação para fases futuras: `tests/test_idempotency.py` atualmente testa apenas `fakeredis`; testes de integração permanentes em `tests/` com marcador/opt-in para Redis real podem ser adicionados na Phase 17 ou posterior se desejado.)*

## Security Domain

> Habilitado (`workflow.security_enforcement: true`, `security_asvs_level: 1` em `.planning/config.json`).

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | No | N/A nesta fase (sem endpoints de login de usuário; credenciais de banco/Redis são de serviço local) |
| V3 Session Management | No | N/A nesta fase |
| V4 Access Control | Yes | Isolamento do banco destrutivo (`viralpanel_test`) via `get_verified_test_db_url()` e `ALLOW_DESTRUCTIVE_TEST_DATABASE` em `tests/test_migrations.py` |
| V5 Input Validation | Yes | Validação estrita de URL em `get_verified_test_db_url()` (`SAFE_LOCAL_HOSTS`, driver `postgresql`, banco `viralpanel_test`) |
| V6 Cryptography / Secrets | Yes | Zero exposição de valores do `.env`, `DATABASE_URL` ou senhas em logs, comandos, relatórios ou `git` |

### Known Threat Patterns for PostgreSQL + Redis + Docker Compose (Windows Local)

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Vazamento de segredos do `.env` em stdout/logs de verificação | Information Disclosure | Nunca imprimir conteúdo completo de `.env` nem `settings.database_url` sem mascaramento; usar `urlparse` apenas para validar esquema/host/porta/nome do banco. |
| Destruição acidental do banco runtime `viralpanel` por testes de migração | Tampering / Denial of Service | Nunca apontar `TEST_DATABASE_URL` para `viralpanel`; usar exclusivamente `viralpanel_test` com limpeza imediata das variáveis de ambiente após o teste. |
| Exposição indevida de portas sem bind local (se houver rede externa) | Elevation of Privilege / Spoofing | Para execução no host Windows, manter `docker-compose.yml` conforme padrão do projeto e garantir firewall do Windows bloqueando acesso externo às portas `5432`/`6379`. |
| Lock órfão deixado em Redis após sonda de verificação | Denial of Service | Executar `release_lock(probe_key)` dentro de bloco `finally` usando chave única efêmera (`infra-probe-<uuid>`). |

## Sources

### Primary (HIGH confidence)
- [docker-compose.yml](file:///c:/Users/Windows%20Lite%20BR/Documents/GitHub/viralpanel/docker-compose.yml) - Definição de `postgres:16-alpine`, `redis:7-alpine`, healthchecks e portas.
- [alembic/env.py](file:///c:/Users/Windows%20Lite%20BR/Documents/GitHub/viralpanel/alembic/env.py) - Resolução dinâmica de URL e `compare_type=True`.
- [alembic/versions/001_initial_schema.py](file:///c:/Users/Windows%20Lite%20BR/Documents/GitHub/viralpanel/alembic/versions/001_initial_schema.py) e [002_add_metadata_json_to_scripts.py](file:///c:/Users/Windows%20Lite%20BR/Documents/GitHub/viralpanel/alembic/versions/002_add_metadata_json_to_scripts.py) - Cadeia `001 -> 002 (head)`.
- [src/viralpanel/config.py](file:///c:/Users/Windows%20Lite%20BR/Documents/GitHub/viralpanel/src/viralpanel/config.py), [database.py](file:///c:/Users/Windows%20Lite%20BR/Documents/GitHub/viralpanel/src/viralpanel/database.py), [idempotency.py](file:///c:/Users/Windows%20Lite%20BR/Documents/GitHub/viralpanel/src/viralpanel/idempotency.py), [models.py](file:///c:/Users/Windows%20Lite%20BR/Documents/GitHub/viralpanel/src/viralpanel/models.py), [tasks.py](file:///c:/Users/Windows%20Lite%20BR/Documents/GitHub/viralpanel/src/viralpanel/tasks.py), [api/routes.py](file:///c:/Users/Windows%20Lite%20BR/Documents/GitHub/viralpanel/src/viralpanel/api/routes.py) - Contratos de runtime verificados diretamente no código.
- [tests/test_migrations.py](file:///c:/Users/Windows%20Lite%20BR/Documents/GitHub/viralpanel/tests/test_migrations.py) e [.planning/quick/261120-2u1-validate-postgres16-zero-drift/run_validation.ps1](file:///c:/Users/Windows%20Lite%20BR/Documents/GitHub/viralpanel/.planning/quick/261120-2u1-validate-postgres16-zero-drift/run_validation.ps1) - Guardas de segurança PostgreSQL e padrão Windows PowerShell de inicialização Docker Desktop.

### Secondary (MEDIUM confidence)
- Saídas de sondagem executadas nesta sessão (`.venv\Scripts\pytest.exe`, `.venv\Scripts\python.exe`, `docker --version`, `Get-NetTCPConnection`).

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - Todas as versões e dependências foram diretamente verificadas em `.venv`, `pyproject.toml` e `docker-compose.yml`.
- Architecture: HIGH - Todos os pontos de entrada (`alembic/env.py`, `SessionLocal`, `IdempotencyManager`, `tasks.py`, `/api/health`) foram lidos diretamente.
- Pitfalls: HIGH - Daemon Docker parado confirmado empiricamente nesta sessão; armadilhas de Windows loopback, `lru_cache` e `postgres_data` validadas contra código e histórico do projeto (`261120-2u1`).

**Research date:** 2026-12-01
**Valid until:** 2026-12-31 (stack de infraestrutura estável)
