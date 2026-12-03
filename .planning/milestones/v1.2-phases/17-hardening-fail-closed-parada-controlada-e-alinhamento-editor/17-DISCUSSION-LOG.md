# Phase 17: Hardening Fail-Closed, Parada Controlada e Alinhamento Editorial ZUNTO! - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-02
**Phase:** 17-Hardening Fail-Closed, Parada Controlada e Alinhamento Editorial ZUNTO!
**Areas discussed:** Parada controlada e lazy-init de serviços, Política fail-closed de Voz/Mocks/Studio, Alinhamento editorial ZUNTO!, Matriz de testes de falha e mocks residuais

---

## Parada controlada e lazy-init de serviços

| Option | Description | Selected |
|--------|-------------|----------|
| Parâmetro `stop_after` + CLI | `stop_after: str \| None = None` em `trigger_daily_pipeline` / `_run_pipeline` + subcomando CLI `viralpanel run-pipeline --stop-after production` | ✓ |
| Variável de ambiente | `PIPELINE_STOP_AFTER="production"` lida por Settings | |
| Função separada | Função dedicada `run_discovery_to_studio()` sem alterar `trigger_daily_pipeline` | |

| Option | Description | Selected |
|--------|-------------|----------|
| Lazy-init em `build_default_services()` | Aceita `stop_after` e não instancia `SupervisionService`/`PublishingService` quando `stop_after="production"` | ✓ |
| Instanciar sempre os 5 | Continuar instanciando os 5 serviços e falhar apenas na invocação | |

| Option | Description | Selected |
|--------|-------------|----------|
| `stage="production"`, `status="success"` | Mantém padrão de `tasks.py` até v1.3+ e `SourceVideo.status="produced"` | ✓ |
| `stage="production_stopped"` | Novo stage específico para parada controlada | |

**User's choice:** Opções recomendadas em todas as 3 perguntas.

---

## Política fail-closed de Voz, Mocks e Studio

| Option | Description | Selected |
|--------|-------------|----------|
| `MockVoiceSynthesizer` apenas com `pipeline_mock_mode=True` | Com `False`, falha de Edge-TTS/XTTS levanta `RuntimeError` imediatamente | ✓ |
| Nunca incluir `MockVoiceSynthesizer` automaticamente | Exigir injeção explícita até em mock mode | |

| Option | Description | Selected |
|--------|-------------|----------|
| Apenas plataformas configuradas; erro se nenhuma | Em `PIPELINE_MOCK_MODE=false`, sem `MockPublisher` para faltantes; `RuntimeError`/`ValueError` se nenhuma configurada | ✓ |
| Exigir todas as 3 plataformas | Falhar se qualquer uma das 3 não tiver credencial | |

| Option | Description | Selected |
|--------|-------------|----------|
| Falhar fechado sem `TELEGRAM_BOT_TOKEN` | Com `PIPELINE_MOCK_MODE=false`, levantar `ValueError`/`RuntimeError` em vez de `MockTelegramClient()` | ✓ |
| Fallback apenas com `supervised_mode=False` | Permitir `MockTelegramClient()` em modo não supervisionado | |

**User's choice:** Opções recomendadas em todas as 3 perguntas.

---

## Alinhamento editorial ZUNTO!

| Option | Description | Selected |
|--------|-------------|----------|
| Atualizar `PERSONA` (Gemini + Groq) para ZUNTO! | Curiosidades, ciência, tecnologia, descobertas e mistérios + tom ZUNTO! | ✓ |
| Tornar nicho configurável via YAML | Parametrizar nicho no `Settings`/YAML | |

| Option | Description | Selected |
|--------|-------------|----------|
| Alinhar `DEFAULT_HASHTAGS`, `PLATFORM_SPECIFIC_TAGS`, `title` fallback e `tiktok.py` | Sincronizar `metadata.py` e fallbacks de `TikTokDiscoveryScraper` com `DiscoverySettings()` | ✓ |
| Alterar apenas `DEFAULT_HASHTAGS` e `tiktok.py` | Manter `PLATFORM_SPECIFIC_TAGS` intacto | |

**User's choice:** Opções recomendadas em ambas as perguntas.

---

## Contrato da matriz de testes de falha e mocks residuais

| Option | Description | Selected |
|--------|-------------|----------|
| Atualizar asserções antigas + suíte dedicada | Atualizar `test_publishing_metadata.py` para ZUNTO! e adicionar testes explícitos de falha e parada controlada | ✓ |
| Manter testes antigos intactos | Apenas adicionar novos testes em arquivo separado | |

**User's choice:** Opção recomendada.

---

## the agent's Discretion
- Nomenclatura exata de exceções (`RuntimeError` vs `ValueError`) consistente com os módulos existentes.
- Organização dos novos testes nos arquivos de teste existentes ou dedicados.

## Deferred Ideas
None — discussion stayed within phase scope.
