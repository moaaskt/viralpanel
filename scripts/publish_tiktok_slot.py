#!/usr/bin/env python3
"""Dispatch cronometrado: publica um vídeo pronto no TikTok via Content Posting API.

Uso (a partir de ~/workspace/viralpanel, com o venv ativo):
    python scripts/publish_tiktok_slot.py \
        --video /caminho/video.mp4 \
        --title "TÍTULO" \
        --caption "legenda..." \
        --hashtags curiosidades,vocenaosabia,zunto,ciencia,fatos \
        [--dry-run]

--dry-run valida arquivo, metadados e expiração do token SEM tocar na API.
Sem --dry-run, publica imediatamente (o publisher recusa scheduled_for
futuro por design; o agendamento é feito pelo cron que chama este script
no horário do slot). O publisher renova o access token sozinho quando
expirado. Resultado em JSON no stdout; log em JSON no arquivo --log.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Permite rodar de qualquer cwd: garante que src/ do repo esteja no path.
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))


def build_metadata(title: str, caption: str, hashtags: list[str]):
    from viralpanel.publishing.metadata import PostMetadata

    tags = [t.strip().lstrip("#") for t in hashtags if t.strip()]
    hash_str = " ".join(f"#{t}" for t in tags)
    formatted = caption.strip()
    if hash_str and hash_str not in formatted:
        formatted = f"{formatted} {hash_str}".strip()
    return PostMetadata(
        platform="tiktok",
        title=(title.strip() or "Você não sabia. Agora sabe.")[:120],
        description=caption.strip(),
        hashtags=tags,
        formatted_caption=formatted,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", required=True, help="Caminho do MP4 (1080x1920).")
    parser.add_argument("--title", required=True)
    parser.add_argument("--caption", required=True)
    parser.add_argument("--hashtags", default="", help="Separadas por vírgula, sem #.")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--log", default="", help="Arquivo JSON para gravar o resultado.")
    args = parser.parse_args()

    video = Path(args.video)
    result: dict = {"video": str(video), "dry_run": args.dry_run}
    try:
        if not video.exists():
            result.update({"success": False, "error": f"Arquivo não encontrado: {video}"})
            print(json.dumps(result, ensure_ascii=False))
            return 1

        metadata = build_metadata(args.title, args.caption, args.hashtags.split(","))
        result["formatted_caption"] = metadata.formatted_caption

        from viralpanel.config import get_settings
        from viralpanel.publishing.tiktok import TikTokPublisher

        settings = get_settings()
        result["token_expires_at"] = str(settings.tiktok_token_expires_at)
        result["refresh_expires_at"] = str(settings.tiktok_refresh_expires_at)

        publisher = TikTokPublisher()
        if args.dry_run:
            result.update({"success": True, "status": "dry_run_ok"})
            print(json.dumps(result, ensure_ascii=False))
            return 0

        res = publisher.publish(video_path=video, metadata=metadata)
        result.update(
            {
                "success": res.success,
                "status": res.status,
                "url": res.url,
                "publication_id": res.publication_id,
                "error": res.error_message,
            }
        )
        print(json.dumps(result, ensure_ascii=False))
        return 0 if res.success else 1
    finally:
        if args.log:
            try:
                Path(args.log).write_text(
                    json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
                )
            except Exception:
                pass


if __name__ == "__main__":
    raise SystemExit(main())
