# Phase 20: Bot Telegram Interativo & Publicação Social Oficial - Research

**Researched:** 2026-12-07
**Domain:** Telegram Bot API (Webhook + Polling), FastAPI, Official Social Publishing APIs (TikTok Content Posting API v2, Meta Graph API v21.0, YouTube Data API v3)
**Confidence:** HIGH

## Summary

A Phase 20 consolida os dois pilares finais para autonomizar o ciclo supervisionado antes da homologação ao vivo (Phase 21): o receptor interativo de callbacks do Telegram (`PUB-01`) e os adaptadores oficiais de publicação nas três plataformas (`PUB-02`).

No código atual, `src/viralpanel/telegram/approval.py` e `src/viralpanel/telegram/service.py` já implementam envio de preview de vídeo (`send_approval_request`) e processamento de callback (`SupervisionService.process_callback`), mas apenas com ações binárias (`approve:<run_id>` / `reject:<run_id>`) e **sem** receptor HTTP (webhook FastAPI) nem loop de polling (`getUpdates`), além de não validar `chat_id` contra `TELEGRAM_CHAT_ID`. Nos adaptadores de publicação (`src/viralpanel/publishing/`), `TikTokPublisher` apenas chama `/v2/post/publish/video/init/` sem executar o `PUT` binário dos chunks na `upload_url` retornada; `InstagramPublisher` cria o container `/media` sem `video_url`/resumable upload (`rupload.facebook.com`) nem polling de status `FINISHED` antes de `/media_publish`; `YouTubePublisher` usa `refresh_token` diretamente no header `Authorization: Bearer` em vez de trocá-lo por `access_token` via OAuth 2.0 (`https://oauth2.googleapis.com/token`); e `PublishingService.publish_asset()` publica em todas as plataformas configuradas sem aceitar filtro `platforms: list[str] | None`.

**Primary recommendation:** Estender o protocolo de callback do Telegram para suportar aprovação granular por plataforma (`approve_platform:<platform>:<run_id>`, `approve_all:<run_id>`, `reject:<run_id>`) com validação estrita de `chat_id`, expor `POST /api/telegram/webhook` no FastAPI e `viralpanel telegram-poll` na CLI, e completar os fluxos binários/OAuth reais nos três publicadores com `PublishingService.publish_asset(..., platforms=...)` cobertos por testes de contrato HTTP mockado.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **D-01:** Implementar receptor via webhook FastAPI (`POST /api/telegram/webhook`) **e** suporte opcional a polling (`getUpdates`) via subcomando CLI (`viralpanel telegram-poll`) para desenvolvimento local sem túnel HTTPS.
- **D-02:** Suportar aprovação granular por plataforma no Telegram (botões individuais TikTok / Instagram / YouTube além de "Aprovar Todas" e "Rejeitar"), validando estritamente que o `chat_id` do callback corresponde ao `TELEGRAM_CHAT_ID` autorizado (fail-closed contra chats não autorizados).
- **D-03:** Implementar/consolidar upload binário em chunks na TikTok Content Posting API v2, resumable upload na Meta Graph API v21.0 (Instagram Reels) e OAuth 2.0 token refresh + stream multipart na YouTube Data API v3, com `PublishingService.publish_asset(..., platforms=...)` suportando publicação granular por plataforma.
- **D-04:** Validar todos os adaptadores e fluxos de webhook/polling com testes completos em HTTP mockado/contrato na Phase 20, deixando a homologação ao vivo com contas reais para a Phase 21.

### the agent's Discretion
- Detalhes de implementação interna dos chunks, retry/backoff de polling de status de container na Meta, e formatação das mensagens de feedback no Telegram.

### Deferred Ideas (OUT OF SCOPE)
- Homologação ao vivo com contas reais e registro de `Publication`s em produção (Phase 21 / `PUB-03`).
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| PUB-01 | Bot Telegram interativo (webhook ou polling `getUpdates`) processando callbacks humanos reais de aprovação/rejeição com preview de vídeo antes da publicação. | `TelegramClient.get_updates()`, `POST /api/telegram/webhook` em `api/routes.py`, subcomando `telegram-poll` em `cli.py`, teclado inline granular e validação fail-closed de `chat_id` em `approval.py` e `SupervisionService`. |
| PUB-02 | Publicação oficial com upload binário em chunks na TikTok Content Posting API v2, resumable upload na Meta Graph API v21.0 (Instagram Reels) e OAuth 2.0 token refresh + stream multipart na YouTube Data API v3, com aprovação granular por plataforma. | Upload `PUT` em chunks no `TikTokPublisher`, `upload_type=resumable` + polling `status_code=FINISHED` no `InstagramPublisher`, troca de `refresh_token` em `oauth2.googleapis.com/token` no `YouTubePublisher`, e parâmetro `platforms` em `PublishingService.publish_asset()`. |
</phase_requirements>

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Receptor Webhook Telegram (`POST /api/telegram/webhook`) | API / Backend | — | Recebe `Update` JSON da Telegram Bot API, valida `chat_id` e delega ao `SupervisionService`. |
| Receptor Polling Telegram (`viralpanel telegram-poll`) | CLI / Worker | API / Backend | Consome `getUpdates` com `offset` incremental para dev local sem túnel HTTPS, reutilizando o mesmo `SupervisionService`. |
| Aprovação Granular & Persistência de Decisão | API / Backend | Database / Storage | `SupervisionService.process_callback` valida `TELEGRAM_CHAT_ID`, atualiza `PipelineRun.run_metadata` / `SourceVideo.status` e aciona `PublishingService`. |
| Publicação Social Oficial (TikTok, Instagram, YouTube) | API / Backend (Publishing) | Database / Storage | Adaptadores executam chamadas HTTP oficiais (`urllib.request`) e `PublishingService` persiste `Publication` no PostgreSQL. |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Python `urllib.request` | stdlib (Python 3.12) | Chamadas HTTP nativas para Telegram Bot API, TikTok v2, Meta Graph v21.0 e YouTube v3 | Já adotado em `client.py`, `tiktok.py`, `instagram.py` e `youtube.py`; zero dependências extras e fácil de mockar via `unittest.mock.patch("urllib.request.urlopen")`. |
| FastAPI | já instalado no projeto | Endpoint `POST /api/telegram/webhook` | Router já existente em `src/viralpanel/api/routes.py`. |
| SQLAlchemy | já instalado no projeto | Persistência de `PipelineRun`, `Asset` e `Publication` | ORM padrão do projeto. |
| `argparse` | stdlib (Python 3.12) | Subcomando `viralpanel telegram-poll` | Padrão já usado em `src/viralpanel/cli.py`. |

**Installation:**
Nenhuma nova dependência externa necessária.

## Architecture Patterns

### System Architecture Diagram

```
[Telegram User] --(inline button click)--> [Telegram Bot API]
                                              |          |
                    (Webhook POST) -----------+          +----------- (getUpdates polling)
                          |                                                  |
                          v                                                  v
             [FastAPI /api/telegram/webhook]                    [CLI: viralpanel telegram-poll]
                          |                                                  |
                          +--------------------+-----------------------------+
                                               |
                                               v
                                 [SupervisionService.process_update]
                                  |-- Valida chat_id == TELEGRAM_CHAT_ID (fail-closed)
                                  |-- Parse callback_data (approve_platform / approve_all / reject)
                                  |-- Atualiza PipelineRun & SourceVideo no PostgreSQL
                                  |-- answer_callback_query()
                                  v
                        [PublishingService.publish_asset(..., platforms=...)]
                         |-- tiktok:    INIT -> PUT chunks (upload_url)
                         |-- instagram: POST /media (resumable) -> rupload -> poll FINISHED -> media_publish
                         |-- youtube:   POST oauth2/token (refresh) -> POST multipart/related videos
                         v
                        [PostgreSQL: Publication]
```

### Pattern 1: Callback Data Granular e Retrocompatível
**What:** Estender `build_approval_inline_keyboard(run_id)` em `src/viralpanel/telegram/approval.py` para emitir 3 linhas de botões:
1. Plataformas individuais: `TikTok 🎵` (`approve_platform:tiktok:<run_id>`), `Instagram 📸` (`approve_platform:instagram:<run_id>`), `YouTube ▶️` (`approve_platform:youtube:<run_id>`).
2. Ações globais: `Aprovar Todas ✅` (`approve_all:<run_id>`), `Rejeitar ❌` (`reject:<run_id>`).
**Backward compatibility:** `parse_approval_callback_data` deve continuar aceitando `approve:<run_id>` (mapeando para `approve_all` ou `("approve", run_id, None)`) para não quebrar testes existentes em `tests/test_telegram_approval.py`.

### Pattern 2: Validação Fail-Closed de `chat_id`
**What:** Tanto no webhook FastAPI quanto no `SupervisionService.process_callback(..., chat_id=...)`, extrair `callback_query.message.chat.id` (como `str`) e comparar com `settings.telegram_chat_id`. Se `TELEGRAM_CHAT_ID` não estiver configurado ou `chat_id != str(settings.telegram_chat_id)`, rejeitar imediatamente (HTTP 403 no webhook ou `PermissionError`/`ValueError` no serviço) sem alterar o banco nem publicar.

### Pattern 3: TikTok Content Posting API v2 (2 Etapas)
**What:**
1. `POST https://open.tiktokapis.com/v2/post/publish/video/init/` com `source="FILE_UPLOAD"`, `video_size`, `chunk_size`, `total_chunk_count`.
2. Extrair `data.upload_url` e `data.publish_id` da resposta.
3. Executar `PUT <upload_url>` enviando os bytes do vídeo em chunks com headers `Content-Type: video/mp4`, `Content-Range: bytes {start}-{end}/{total_size}`, `Content-Length: {chunk_len}`.

### Pattern 4: Meta Graph API v21.0 (Resumable Upload + Status Polling)
**What:**
1. `POST /{account_id}/media` com `media_type=REELS`, `upload_type=resumable`, `caption`, `access_token` -> retorna `id` (creation_id) e `uri` (upload URI em `rupload.facebook.com`).
2. `POST <upload_uri>` com header `Authorization: OAuth <access_token>`, `offset: 0`, `file_size: <size>` e body binário do vídeo.
3. Polling `GET /{creation_id}?fields=status_code&access_token=...` até `status_code == "FINISHED"` (com limite de tentativas e erro explícito se `ERROR`).
4. `POST /{account_id}/media_publish` com `creation_id` e `access_token`.

### Pattern 5: YouTube Data API v3 (OAuth 2.0 Refresh Token)
**What:**
Antes de chamar `UPLOAD_ENDPOINT`, se `self.access_token` estiver ausente e `self.refresh_token` estiver presente, fazer `POST https://oauth2.googleapis.com/token` (`application/x-www-form-urlencoded`) com `client_id` (`settings.youtube_client_id`), `client_secret`, `refresh_token`, `grant_type=refresh_token` para obter `access_token` válido.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Parsing de `Update` do Telegram | Parser ad-hoc espalhado em rotas e CLI | Método único `SupervisionService.process_telegram_update(db, update, publishing_service)` | Garante que webhook e `telegram-poll` compartilhem exatamente a mesma validação de `chat_id` e fluxo de negócio. |
| Roteamento de plataformas | `if/elif` duplicado em `SupervisionService` | `PublishingService.publish_asset(..., platforms: list[str] | None = None)` | Centraliza filtro de plataformas e persistência de `Publication`. |

## Common Pitfalls

### Pitfall 1: `telegram-poll` sem `offset` incremental
**What goes wrong:** Processar o mesmo `callback_query` repetidamente a cada ciclo de `getUpdates`.
**How to avoid:** Passar `offset = last_update_id + 1` na chamada seguinte de `getUpdates`.

### Pitfall 2: `TikTokPublisher` ignorando `upload_url`
**What goes wrong:** Chamar apenas `/video/init/` retorna `publish_id`, mas o vídeo nunca é enviado ao TikTok.
**How to avoid:** Verificar presença de `upload_url` na resposta de `init` e executar o `PUT` binário com `Content-Range` correto.

### Pitfall 3: `YouTubePublisher` usando `refresh_token` como `Bearer`
**What goes wrong:** A API do Google rejeita `Authorization: Bearer <refresh_token>` com HTTP 401.
**How to avoid:** Sempre trocar `refresh_token` por `access_token` em `https://oauth2.googleapis.com/token` antes do upload multipart.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest (execução via ambiente Python do projeto) |
| Config file | `pyproject.toml` / `tests/` |
| Quick run command | `pytest tests/test_telegram_approval.py tests/test_telegram_client.py tests/test_publishers.py tests/test_publishing_service.py tests/test_api.py tests/test_cli.py -q` |
| Full suite command | `pytest tests/ -q` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| PUB-01 | Teclado granular + parser de callback + validação `chat_id` | unit | `pytest tests/test_telegram_approval.py -q` | ✅ |
| PUB-01 | `TelegramClient.get_updates()` com `offset` | unit | `pytest tests/test_telegram_client.py -q` | ✅ |
| PUB-01 | Webhook `POST /api/telegram/webhook` (autorizado e 403 não autorizado) | integration | `pytest tests/test_api.py -q` | ✅ |
| PUB-01 | Subcomando CLI `viralpanel telegram-poll` | unit | `pytest tests/test_cli.py -q` | ✅ |
| PUB-02 | TikTok chunked `PUT`, Instagram resumable + polling, YouTube OAuth refresh | unit (mocked HTTP) | `pytest tests/test_publishers.py -q` | ✅ |
| PUB-02 | `PublishingService.publish_asset(..., platforms=...)` | unit | `pytest tests/test_publishing_service.py -q` | ✅ |

### Sampling Rate
- **Per task commit:** Quick run command nos arquivos afetados
- **Per wave merge:** `pytest tests/test_telegram_approval.py tests/test_telegram_client.py tests/test_publishers.py tests/test_publishing_service.py tests/test_api.py tests/test_cli.py -q`
- **Phase gate:** Full suite green before `/gsd-verify-work`

### Wave 0 Gaps
None — existing test infrastructure covers all phase requirements.

## Security Domain

### Applicable ASVS Categories
| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | yes | OAuth 2.0 refresh token flow (YouTube), Bearer tokens (TikTok/Meta) |
| V4 Access Control | yes | Validação estrita `chat_id == TELEGRAM_CHAT_ID` (fail-closed) no webhook e polling |
| V5 Input Validation | yes | Validação de `callback_data` e payload `Update` do Telegram |

### Known Threat Patterns for Stack
| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Spoofed Telegram callback de chat não autorizado | Spoofing / Elevation of Privilege | Verificar `callback_query.message.chat.id == settings.telegram_chat_id` antes de qualquer escrita no DB ou publicação. |
| Vazamento de tokens em logs/erros | Information Disclosure | Nunca logar `access_token`, `refresh_token` ou `bot_token` em mensagens de erro. |

## Sources

### Primary (HIGH confidence)
- Código-fonte inspecionado na sessão:
  - `src/viralpanel/telegram/approval.py`
  - `src/viralpanel/telegram/service.py`
  - `src/viralpanel/telegram/client.py`
  - `src/viralpanel/api/routes.py`
  - `src/viralpanel/cli.py`
  - `src/viralpanel/publishing/tiktok.py`
  - `src/viralpanel/publishing/instagram.py`
  - `src/viralpanel/publishing/youtube.py`
  - `src/viralpanel/publishing/service.py`

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - Tudo já está presente no repositório (`urllib.request`, FastAPI, SQLAlchemy, `argparse`).
- Architecture: HIGH - Lacunas exatas identificadas diretamente nos arquivos-fonte.
- Pitfalls: HIGH - Mapeados a partir dos fluxos atuais incompletos.

**Research date:** 2026-12-07
**Valid until:** 2027-01-06
