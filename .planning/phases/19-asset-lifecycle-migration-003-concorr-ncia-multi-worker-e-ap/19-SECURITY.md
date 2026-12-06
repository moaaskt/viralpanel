---
phase: "19"
slug: "asset-lifecycle-migration-003-concorr-ncia-multi-worker-e-ap"
status: verified
threats_open: 0
asvs_level: 1
created: "2026-12-03"
---

# Phase 19 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| Worker / StorageManager → Filesystem & PostgreSQL | Remoção física de diretórios de runs expirados e atualização de `Asset.status` | Caminhos locais de mídia e estado de ciclo de vida |
| Workers Celery ↔ PostgreSQL | Vários workers competindo pelo mesmo `SourceVideo` | Reserva, lease e status do candidato |
| API REST (`ScriptSchema`) → Cliente | Serialização de `metadata_json` | Metadados editoriais de roteiro |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-19-01 | Tampering | `StorageManager.cleanup_old_runs()` | medium | mitigate | `_safe()` em `storage.py` exige `is_relative_to(self.base_dir)` antes do `rmtree`; falha de commit chama `db.rollback()` | closed |
| T-19-02 | Repudiation | `alembic/versions/003_add_status_to_assets.py` | low | mitigate | `001` e `002` permanecem imutáveis; `Asset.purged_at` UTC é gravado na purga | closed |
| T-19-03 | Tampering | `DiscoveryService.select_best_candidate()` | high | mitigate | `with_for_update(skip_locked=True)` no PostgreSQL, `reservation_token` único e `lease_expires_at`; updates seguintes passam por fencing | closed |
| T-19-04 | Denial of Service | `tasks.py` retry recovery | medium | mitigate | Retry retoma candidato `analyzing`/`scripted` pelo `claimed_run_id` do mesmo run | closed |
| T-19-05 | Information Disclosure | `ScriptSchema.metadata_json` | low | accept | Metadados editoriais já expostos no painel interno; ver Accepted Risks Log | closed |
| T-19-SC | Tampering | npm/pip/cargo installs | high | mitigate | Nenhum pacote novo nesta fase | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above workflow.security_block_on count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-19-05 | T-19-05 | `metadata_json` contém metadados editoriais de roteiro já públicos no painel interno. Disposition `accept` no plano 19-02. | phase-19 plan | 2026-12-03 |

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-03 | 6 | 6 | 0 | gsd-execute-phase (ASVS L1 grep) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-03
