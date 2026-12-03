---
phase: "16"
slug: "infraestrutura-postgresql-16-redis-e-integridade-do-schema"
status: verified
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
asvs_level: 1
created: "2026-12-01"
---

# Phase 16 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| `.env` / Settings → Stdout & Logs | Credenciais `POSTGRES_PASSWORD`, `DATABASE_URL`, `TEST_DATABASE_URL` e tokens cruzam `.env` para processos Python/Alembic/pytest e não podem vazar em stdout, stderr, tracebacks ou relatórios. | Segredos de banco e tokens de API (alta sensibilidade) |
| Processo de Teste Destrutivo → Bancos PostgreSQL | O ciclo `downgrade base -> upgrade head` em `tests/test_migrations.py` apaga todas as tabelas do banco conectado e deve ser isolado estritamente em `viralpanel_test`, nunca atingindo `viralpanel`. | Comandos DDL destrutivos / schema PostgreSQL |
| Docker Compose Ports (`5432`, `6379`) → Host Windows / Rede | `docker-compose.yml` mapeia `127.0.0.1:${POSTGRES_PORT:-5432}:5432` e `127.0.0.1:${REDIS_PORT:-6379}:6379`, exigindo comprovação empírica pré-start e pós-start de isolamento local-only. | Conexões TCP PostgreSQL 16 e Redis 7 |
| Sonda `IdempotencyManager` → Namespace Redis `viralpanel:lock:*` | Chaves de lock gravadas durante a verificação no Redis real podem bloquear execuções futuras se não forem liberadas em caso de exceção. | Chaves de controle de concorrência distribuída |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-16-01 | Information Disclosure | `.env`, `Settings.database_url`, logs/exceções de execução | high | mitigate | `sanitize_text(...)` / `build_sanitizer(...)` aplicados em `16-01-PLAN.md` (Tasks 1, 2 e 3) sobre `stdout`/`stderr` de `pytest` e blocos `try ... except Exception`; `16-01-SUMMARY.md` verificado com zero exposição de segredos ou URLs DSN não mascaradas. | closed |
| T-16-02 | Tampering | `tests/test_migrations.py` vs banco runtime `viralpanel` | high | mitigate | Banco isolado `viralpanel_test` provisionado idempotentemente no contêiner `postgres:16-alpine` e consumido apenas via `env` de subprocesso (`assert make_url(test_url).database == 'viralpanel_test'`); `alembic current` em `viralpanel` confirmado em `002 (head)` antes e depois (`10 passed, 0 skipped`). | closed |
| T-16-03 | Spoofing | `docker-compose.yml` (`5432`/`6379`), listeners Windows e Windows Firewall | high | mitigate | Binds restritos a `127.0.0.1` (`d3c478a`), avaliador estrutural do firewall validado por 6 fixtures determinísticas (`FIREWALL_PARSER_SELFTEST_OK 6/6`), gate pré-start (`PRE_START_GATE_OK`, `unrestricted_ports=[]`) e pós-start (`PORT_EXPOSURE_CHECK_OK strict_loopback=True` em `127.0.0.1:5432` e `127.0.0.1:6379`). | closed |
| T-16-04 | Denial of Service | `IdempotencyManager` / Redis `viralpanel:lock:*` | medium | mitigate | Chave efêmera única (`infra-probe-<uuid>`) com `ttl_seconds=30` e `mgr.release_lock(probe_key)` garantido em bloco `finally`; auditoria pós-sonda confirmou `orphan_redis_keys=0` e `probe_rows=0`. | closed |
| T-16-SC | Tampering | Dependências `pip`/`npm`/`cargo` | low | accept | Nenhuma instalação de pacote externo (`pip`/`npm`/`cargo`) realizada na Phase 16; `pyproject.toml` e `.venv` permaneceram congelados e inalterados. | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above workflow.security_block_on count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-16-01 | T-16-SC | Nenhum pacote novo foi instalado ou atualizado nesta fase puramente operacional; `.venv` e `pyproject.toml` permaneceram inalterados. | GSD Security Gate (ASVS L1) | 2026-12-01 |

*Accepted risks do not resurface in future audit runs.*

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-01 | 5 | 5 | 0 | gsd-secure-phase (ASVS L1) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-01
