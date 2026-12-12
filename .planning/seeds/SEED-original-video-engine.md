# Seed: Motor de Produção de Vídeos Originais Orientado por Tendências

**Captured:** 2026-12-09
**Status:** Backlog / Futuro (após Milestone v1.3 / Phase 21)
**Priority:** Strategic

## Objetivo
Implementar um motor de produção de vídeos originais orientado por tendências para o ViralPanel/ZUNTO, eliminando a dependência exclusiva de vídeos brutos do TikTok (sujeitos a `hard_subs` e `watermark`).

## Capacidades Previstas
- Identificar temas e vídeos de referência com potencial de viralização.
- Analisar ganchos, narrativa, estrutura e ritmo.
- Pesquisar fatos em fontes confiáveis.
- Criar roteiros originais.
- Planejar cenas e elementos visuais automaticamente.
- Produzir narração, imagens, animações e vídeos.
- Reaproveitar o motor de renderização FFmpeg existente (`9:16`) preservando a identidade visual da ZUNTO.
- Validar qualidade técnica/visual antes da aprovação humana via Telegram.

## Modos Independentes
1. **Modo 1:** Produção baseada em tendências e referências (reaction/referência).
2. **Modo 2:** Produção 100% original (sem depender de vídeo de origem do TikTok).

## Dependências com a Phase 21
- **Phase 21 (`PUB-03`):** Precisa concluir a homologação E2E supervisionada (Telegram → Publicação oficial no Facebook Pages Reels / demais plataformas) para validar a infraestrutura de entrega e auditoria antes de adicionar o novo motor de geração visual.
- A partir da Phase 21 concluída, o novo motor pluga diretamente na mesma saída (`Asset(asset_type="final_video")` → aprovação Telegram → `PublishingService`).
