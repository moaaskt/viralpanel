# Phase 20: Bot Telegram Interativo & Publicação Social Oficial - Context

**Gathered:** 2026-12-07
**Status:** Ready for planning

<domain>
## Phase Boundary

Implementar o receptor interativo de callbacks do Telegram (webhook FastAPI `/api/telegram/webhook` + suporte opcional a polling `getUpdates` em CLI/worker para dev local) com aprovação granular por plataforma (TikTok, Instagram, YouTube, além de "Aprovar Todas" e "Rejeitar") restrita ao `TELEGRAM_CHAT_ID` autorizado, e consolidar os adaptadores oficiais de publicação social (upload binário em chunks no TikTok Content Posting API v2, resumable upload na Meta Graph API v21.0 e OAuth 2.0 refresh + multipart upload na YouTube Data API v3) com testes completos em HTTP mockado/contrato (deixando a homologação ao vivo com contas reais para a Phase 21).

</domain>

<decisions>
## Implementation Decisions

### Bot Telegram Interativo (`PUB-01`)
- **D-01:** Implementar receptor via webhook FastAPI (`POST /api/telegram/webhook`) **e** suporte opcional a polling (`getUpdates`) via subcomando CLI (`viralpanel telegram-poll`) para desenvolvimento local sem túnel HTTPS.
- **D-02:** Suportar aprovação granular por plataforma no Telegram (botões individuais TikTok / Instagram / YouTube além de "Aprovar Todas" e "Rejeitar"), validando estritamente que o `chat_id` do callback corresponde ao `TELEGRAM_CHAT_ID` autorizado (fail-closed contra chats não autorizados).

### Publicação Social Oficial (`PUB-02`)
- **D-03:** Implementar/consolidar upload binário em chunks na TikTok Content Posting API v2, resumable upload na Meta Graph API v21.0 (Instagram Reels) e OAuth 2.0 token refresh + stream multipart na YouTube Data API v3, com `PublishingService.publish_asset(..., platforms=...)` suportando publicação granular por plataforma.
- **D-04:** Validar todos os adaptadores e fluxos de webhook/polling com testes completos em HTTP mockado/contrato na Phase 20, deixando a homologação ao vivo com contas reais para a Phase 21.

</decisions>

<canonical_refs>
- `.planning/ROADMAP.md` — Goal e escopo da Phase 20
- `.planning/REQUIREMENTS.md` — `PUB-01`, `PUB-02`
- `src/viralpanel/telegram/approval.py`, `src/viralpanel/telegram/service.py`, `src/viralpanel/telegram/client.py`
- `src/viralpanel/publishing/tiktok.py`, `src/viralpanel/publishing/instagram.py`, `src/viralpanel/publishing/youtube.py`, `src/viralpanel/publishing/service.py`
</canonical_refs>
