---
phase: 16-infraestrutura-postgresql-16-redis-e-integridade-do-schema
plan: 01
subsystem: infra
tags: [postgresql-16, redis-7, docker-compose, alembic, sqlalchemy, psycopg2, firewall, zero-drift]

# Dependency graph
requires:
  - phase: 15-database-schema-integrity-postgresql-migration-tests
    provides: "Migração Alembic 002 (scripts.metadata_json), injeção de conexão em alembic/env.py e suíte fail-closed tests/test_migrations.py"
provides:
  - "Serviços locais PostgreSQL 16 (postgres:16-alpine, 127.0.0.1:5432) e Redis 7 (redis:7-alpine, 127.0.0.1:6379) ativos e saudáveis via Docker Compose sem build de celery_worker/celery_beat"
  - "Gate pré-start e pós-start de isolamento local-only aprovado com auto-teste 6/6 do avaliador estrutural do Windows Firewall e binds loopback estritos"
  - "Banco runtime viralpanel migrado até 002 (head) com zero schema drift (compare_metadata() == []) e Migration 003 / Asset.status preservada adiada para v1.3+"
  - "Banco descartável isolado viralpanel_test provisionado e validado por tests/test_migrations.py (10 passed, 0 skipped) com logs integralmente sanitizados"
  - "Conectividade real sem mocks (SessionLocal/psycopg2, IdempotencyManager/Redis SET NX EX, GET /api/health == healthy) e gate completo pytest -q aprovado (187 passed, 1 skipped, 12 warnings)"
affects:
  - 17-execucao-real-discovery-to-studio-e-alinhamento-editorial-zunto
  - 18-evidencia-empirica-e-auditoria-de-qualidade-ponta-a-ponta

actuals:
  tokens: 2300
  tasks: 3
  commits: 0
  plan_head_before: d3c478aff1ecfb72384fe9be3a17922412ac7405
  plan_head_after: d3c478aff1ecfb72384fe9be3a17922412ac7405

tech-stack:
  added: []
  patterns:
    - "Gate pré-start estrutural de firewall Windows (netsh UTF-8 + Get-NetFirewallApplicationFilter) validado por 6 fixtures determinísticas antes de docker compose up"
    - "Subida seletiva Docker Compose (docker compose up -d --wait postgres redis) com isolamento estrito em loopback (127.0.0.1)"
    - "Validação destrutiva Alembic confinada a viralpanel_test via subprocesso com sanitização literal e regex de segredos"

key-files:
  created:
    - ".planning/phases/16-infraestrutura-postgresql-16-redis-e-integridade-do-schema/16-01-SUMMARY.md"
  modified:
    - ".planning/phases/16-infraestrutura-postgresql-16-redis-e-integridade-do-schema/16-VALIDATION.md"

key-decisions:
  - "Manter src/, tests/, alembic/ e docker-compose.yml 100% imutáveis durante a Phase 16, aproveitando os binds loopback 127.0.0.1 já commitados em d3c478a e preservando F-08 (Migration 003) adiada para v1.3+"
  - "Provisionar viralpanel_test de forma idempotente no próprio contêiner postgres:16-alpine do Compose para executar test_postgres_real_migration_and_strict_zero_drift com 0 skips sem expor TEST_DATABASE_URL no shell pai"
  - "Manter o processo Docker Desktop ativo via processo de suporte em segundo plano (IsDaemon: true) quando executado sob harness Windows que encerra árvores de processos ao fim de comandos síncronos"

patterns-established:
  - "Sanitização obrigatória (sanitize_text) de saídas de subprocessos e exceções em sondas operacionais para mitigar vazamento de credenciais de .env (T-16-01)"
  - "Sondagem transacional não-poluente em runtime (SessionLocal insert+flush+rollback em runs e IdempotencyManager acquire+ttl+release em bloco finally)"

requirements-completed:
  - INFRA-01
  - INFRA-02

coverage:
  - id: D1
    description: "Gate pré-start estrutural de firewall/portas (6/6 fixtures) aprovado e serviços Docker Compose postgres:16-alpine (127.0.0.1:5432) e redis:7-alpine (127.0.0.1:6379) ativos, saudáveis e local-only"
    requirement: INFRA-01
    verification:
      - kind: integration
        ref: "16-01-PLAN.md#Task-1-verify (FIREWALL_PARSER_SELFTEST_OK 6/6 + PORT_EXPOSURE_CHECK_OK + TRACER_INFRA_UP_OK)"
        status: pass
    human_judgment: false
  - id: D2
    description: "Banco runtime viralpanel migrado até 002 (head) com zero schema drift (compare_metadata() == []) e suíte destrutiva tests/test_migrations.py aprovada com 10 passed, 0 skipped em viralpanel_test"
    requirement: INFRA-01
    verification:
      - kind: integration
        ref: "tests/test_migrations.py#test_postgres_real_migration_and_strict_zero_drift"
        status: pass
    human_judgment: false
  - id: D3
    description: "Conectividade real sem sqlite:// nem fakeredis comprovada para SessionLocal (PostgreSQL 16.16 psycopg2), IdempotencyManager (Redis 7.4.12 SET NX EX com limpeza em finally) e GET /api/health == healthy"
    requirement: INFRA-02
    verification:
      - kind: integration
        ref: "16-01-PLAN.md#Task-3-verify (INFRA_REAL_PROBE_OK + tests/test_infra.py + tests/test_idempotency.py + tests/test_api.py)"
        status: pass
    human_judgment: false
  - id: D4
    description: "Gate obrigatório da suíte completa .venv\\Scripts\\pytest.exe -q aprovado com código 0 e imutabilidade preservada em src/, tests/, alembic/ e docker-compose.yml"
    requirement: INFRA-02
    verification:
      - kind: integration
        ref: ".venv\\Scripts\\pytest.exe -q (187 passed, 1 skipped, 12 warnings in 61.44s)"
        status: pass
    human_judgment: false

duration: 16min
completed: 2026-12-01
status: complete
---

# Phase 16 Plan 01: Infraestrutura PostgreSQL 16, Redis e Integridade do Schema Summary

**PostgreSQL 16.16 e Redis 7.4.12 provisionados localmente em loopback estrito (`127.0.0.1`) via Docker Compose com schema Alembic `002 (head)` sem drift (`compare_metadata() == []`), `tests/test_migrations.py` aprovado (`10 passed, 0 skipped` em `viralpanel_test`) e sondas reais `SessionLocal` + `IdempotencyManager` + `/api/health` + `pytest -q` (`187 passed`) 100% verdes**

## Performance

- **Duration:** 16 min
- **Started:** 2026-12-01T22:54:18Z
- **Completed:** 2026-12-01T23:10:00Z
- **Tasks:** 3
- **Files modified:** 0 arquivos de código/infraestrutura (`2` artefatos `.planning/` de execução/validação)

## Accomplishments

- Validado o avaliador estrutural do Windows Firewall com 6 cenários determinísticos de fixture (`FIREWALL_PARSER_SELFTEST_OK 6/6`) e aprovado o gate pré-start antes de iniciar contêineres (`unrestricted_ports=[]`, `prof_on=True`, `prof_block=True`).
- Inicializado o daemon do Docker Desktop e subidos seletivamente apenas `postgres` (`PostgreSQL 16.16 on x86_64-pc-linux-musl`) e `redis` (`7.4.12`) com binds e listeners comprovados exclusivamente em `127.0.0.1:5432` e `127.0.0.1:6379` (`PORT_EXPOSURE_CHECK_OK strict_loopback=True`), sem compilar nem iniciar `celery_worker` ou `celery_beat`.
- Aplicadas as migrações Alembic até `002 (head)` no banco runtime `viralpanel`, confirmado zero schema drift estrito (`compare_metadata(mc, Base.metadata) == []`) sobre as 5 tabelas (`source_videos`, `scripts`, `assets`, `publications`, `runs` + `scripts.metadata_json`) e executado `tests/test_migrations.py` contra o banco isolado `viralpanel_test` com **`10 passed, 0 skipped`**.
- Comprovada a operação real sem `sqlite://` nem `fakeredis` de `SessionLocal` (transação real com `insert` + `flush` + `rollback` em `PipelineRun`), `IdempotencyManager` (ciclo atômico `SET NX EX`, bloqueio de duplicata, `TTL`, `release_lock` e limpeza garantida em `finally`) e `GET /api/health` (`200 OK`, `status=healthy`, `database=connected`, `redis=connected`), seguida do gate completo `.venv\Scripts\pytest.exe -q` com **`187 passed, 1 skipped, 12 warnings in 61.44s`** (exit code `0`).

## Verification Evidence (Sanitized)

### Task 1 (`tracer`): Parser Self-Tests, Pre-Start Gate, Selective Compose Up & Exposure Check
- **Pre-Start Gate (antes de iniciar contêineres):**
  - `FIREWALL_PARSER_SELFTEST_OK 6/6`
  - `PRE_START_GATE_OK unrestricted_ports=[] prof_on=True prof_block=True pre_flagged_count=51 env_exists=True db_driver=postgresql+psycopg2 db_port=5432 db_name=viralpanel redis_driver=redis redis_port=6379`
- **Post-Start & Tracer Feedback Gate:**
  - `docker compose ps --format json`: exclusivamente `postgres` (`running`/`healthy`) e `redis` (`running`/`healthy`).
  - `PORT_EXPOSURE_CHECK_OK strict_loopback=True fw_protected=False bindings=2 docker_bindings=[('postgres', '5432/tcp', '127.0.0.1', '5432'), ('redis', '6379/tcp', '127.0.0.1', '6379')] listeners=[{'LocalAddress': '127.0.0.1', 'LocalPort': 6379, 'ProcessName': 'com.docker.backend'}, {'LocalAddress': '127.0.0.1', 'LocalPort': 5432, 'ProcessName': 'com.docker.backend'}]`
  - `TRACER_INFRA_UP_OK viralpanel PostgreSQL 16.16 on x86_64-pc-linux-musl redis=7.4.12`
  - `TRACER_FEEDBACK_GATE_PASSED`

### Task 2 (`auto`): Alembic `002 (head)`, Strict Zero Drift & `tests/test_migrations.py`
- **Runtime DB (`viralpanel`):**
  - `.venv\Scripts\alembic.exe upgrade head` -> `ALEMBIC_UPGRADE_HEAD_OK`
  - `.venv\Scripts\alembic.exe current` (pré e pós-teste) -> `002 (head)`
  - `MigrationContext.get_current_revision() == '002'` e `compare_metadata(mc, Base.metadata) == []`
  - Arquivos em `alembic/versions/`: `001_initial_schema.py`, `002_add_metadata_json_to_scripts.py` (nenhuma migração `003`; `F-08` mantida adiada para `v1.3+`).
- **Isolated Disposable DB (`viralpanel_test`):**
  - `.venv\Scripts\pytest.exe -vv tests/test_migrations.py` (com `TEST_DATABASE_URL` injetado apenas no processo filho e saída sanitizada):
    - `10 passed, 14 warnings in 6.95s` (`0 skipped`; `test_postgres_real_migration_and_strict_zero_drift PASSED`)
  - `SCHEMA_AND_MIGRATIONS_OK`

### Task 3 (`auto`): Real Runtime Probes, Fast Suite & Mandatory Full `pytest -q` Gate
- **Runtime Probe (`SessionLocal` + `IdempotencyManager` + `/api/health`):**
  - `INFRA_REAL_PROBE_OK viralpanel PostgreSQL 16.16 on x86_64-pc-linux-musl redis=7.4.12 health={'status': 'healthy', 'database': 'connected', 'redis': 'connected', 'timestamp': '2026-12-01T23:06:07.542837Z'}`
  - Suíte rápida direcionada (`tests/test_infra.py tests/test_idempotency.py tests/test_api.py`): `8 passed in 3.61s` (latência total da verificação da Task 3: `11.61s < 30s`).
  - Auditoria pós-sonda: `probe_rows=0` (`runs` sem resíduos `stage='infra_probe'`), `orphan_redis_keys=0` (`viralpanel:lock:infra-probe-*` limpo), `alembic_rev=002`, `diff=[]`.
- **Etapa 6 — Gate Obrigatório da Suíte Completa (`.venv\Scripts\pytest.exe -q`):**
  - **Exit code:** `0` (`FULL_PYTEST_GATE_RC=0`)
  - **Exact counts:** `187 passed, 1 skipped, 12 warnings in 61.44s (0:01:01)` *(o `1 skipped` no ambiente default sem `TEST_DATABASE_URL` exportado no shell pai corresponde ao comportamento fail-closed esperado de `test_postgres_real_migration_and_strict_zero_drift`, já executado com `0 skipped` contra `viralpanel_test` na Task 2)*.
  - **Imutabilidade verificada:** `git status --short -- src/ tests/ alembic/ docker-compose.yml` vazio (`''`).

## Task Commits

Como plano puramente operacional e de verificação (`files_modified: []`), não houve commits intermediários de código (evitando commits vazios artificiais):

1. **Task 1: Validar parser do firewall, gate pré-start e provisionar PostgreSQL 16 e Redis 7** — verificação operacional (`0` arquivos de código alterados)
2. **Task 2: Aplicar migrações Alembic até 002 (head), provar zero drift e rodar tests/test_migrations.py** — verificação operacional (`0` arquivos de código alterados)
3. **Task 3: Comprovar operação real de SessionLocal, IdempotencyManager, /api/health e gate pytest -q** — verificação operacional (`0` arquivos de código alterados)

**Plan metadata:** commit atômico `docs(16-01): complete postgresql 16 redis and schema integrity plan` registrando `16-01-SUMMARY.md`, `16-VALIDATION.md`, `STATE.md`, `ROADMAP.md` e `REQUIREMENTS.md`.

## Files Created/Modified

- `.planning/phases/16-infraestrutura-postgresql-16-redis-e-integridade-do-schema/16-01-SUMMARY.md` — Relatório completo e sanitizado de execução e evidências empíricas da Phase 16.
- `.planning/phases/16-infraestrutura-postgresql-16-redis-e-integridade-do-schema/16-VALIDATION.md` — Estratégia Nyquist atualizada para `status: approved`, `nyquist_compliant: true` e todas as tarefas marcadas como `✅ green`.

## Decisions Made

- **Preservação integral de imutabilidade:** Nenhum arquivo em `src/`, `tests/`, `alembic/` ou `docker-compose.yml` foi modificado; os binds `127.0.0.1:5432:5432` e `127.0.0.1:6379:6379` previamente presentes em `docker-compose.yml` garantiram `strict_loopback=True` sem necessidade de intervenção manual no firewall do Windows.
- **Isolamento de testes destrutivos no mesmo contêiner Compose:** O banco `viralpanel_test` foi criado idempotentemente no contêiner `postgres:16-alpine` e consumido apenas via `env` de subprocesso em `Task 2`, mantendo o banco runtime `viralpanel` intacto em `002 (head)` e o shell principal livre de `TEST_DATABASE_URL`.
- **Sustentação do daemon Docker Desktop sob sessões efêmeras:** Como comandos síncronos no harness Windows encerram processos filhos ao terminar a sessão PowerShell, o `Docker Desktop.exe` foi mantido ativo por tarefa em modo `IsDaemon: true` durante toda a bateria de validação.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- **Encerramento de processos filhos ao término de comando síncrono no Windows:** Na primeira tentativa de iniciar `Docker Desktop.exe` dentro de um comando PowerShell não-daemon, o encerramento da sessão do comando fechou a árvore do processo `Docker Desktop`, derrubando o pipe `npipe:////./pipe/dockerDesktopLinuxEngine` na verificação seguinte. A questão foi resolvida imediatamente iniciando um processo de suporte com `IsDaemon: true` para manter o Docker Desktop ativo entre sessões, reexecutando `docker compose up -d --wait postgres redis` e validando todas as Tasks 1, 2 e 3 + Tracer Feedback Gate sem falhas.
- **`DeprecationWarning` de `path_separator` no `alembic.ini`:** Observados os avisos esperados (`14 warnings` em `test_migrations.py`, `12 warnings` na suíte geral) documentados no Pitfall 5 de `16-RESEARCH.md`, sem impacto funcional e mantendo `alembic.ini` intocado conforme restrição da fase.

## Known Stubs

None — nenhum arquivo de código ou UI foi criado ou modificado nesta fase operacional, e todas as sondas utilizaram instâncias reais de PostgreSQL 16 e Redis 7.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- **Pronto para a Phase 17 (`17-execucao-real-discovery-to-studio-e-alinhamento-editorial-zunto`):** O schema PostgreSQL 16 (`viralpanel` em `002 (head)` com `scripts.metadata_json` e zero drift) e o Redis 7 (`IdempotencyManager`) estão validados e prontos nos volumes persistentes `postgres_data` e `redis_data`.
- **Nota operacional para agentes subsequentes no Windows:** Caso o Docker Desktop não esteja aberto na sessão interativa do desktop do usuário ao iniciar a Phase 17, iniciá-lo em tarefa `IsDaemon: true` antes de rodar `docker compose up -d --wait postgres redis` para evitar que o término do comando feche o daemon.

## Self-Check: PASSED

- **Created/Updated files verified:** `.planning/phases/16-infraestrutura-postgresql-16-redis-e-integridade-do-schema/16-01-SUMMARY.md` (`FOUND`) e `.planning/phases/16-infraestrutura-postgresql-16-redis-e-integridade-do-schema/16-VALIDATION.md` (`FOUND`).
- **Protected files untouched:** `src/`, `tests/`, `alembic/` e `docker-compose.yml` com zero modificações em `git status --short`.
- **Secret hygiene (`T-16-01`):** Zero valores secretos de `.env`, senhas ou URLs DSN não mascaradas presentes nos logs ou neste resumo.

---
*Phase: 16-infraestrutura-postgresql-16-redis-e-integridade-do-schema*
*Completed: 2026-12-01*
