#!/usr/bin/env python3
"""Backfill de publicações feitas fora do pipeline (manuais / conector / navegador).

Cria a cadeia SourceVideo -> Script -> Asset do vídeo (marcada com
``origin="manual_backfill"``) e uma linha de ``Publication`` por plataforma,
para a página "Publicações Oficiais" mostrar o histórico real.

Uso (a partir de ~/workspace/viralpanel, com o venv ativo):

    # Vídeo já publicado (vaca, 2026-12-10):
    python scripts/backfill_manual_publications.py \\
        --video-file ~/workspace/goals/.../zunto-vaca-v2-final.mp4 \\
        --title "Vaca — 5 segredos" \\
        --hook "Você sabia que as vacas têm uma melhor amiga?" \\
        --script-text-file /tmp/roteiro-vaca.txt \\
        --source-url https://www.tiktok.com/@zunto.ofc/video/7717802990119177492 \\
        --published-at 2026-12-10T12:00:00-03:00 \\
        --publication instagram:https://www.instagram.com/reel/DgyLWVRMUlI/ \\
        --publication facebook:https://facebook.com/reel/1719847776335314/ \\
        --publication tiktok:https://www.tiktok.com/@zunto.ofc/video/7717802990119177492 \\
        --publication youtube:https://youtube.com/shorts/wcdrqiXA5AQ

    # Vídeo agendado (tubarão/lua): trocar --published-at por --scheduled-for.
    # A URL pode ficar vazia quando ainda não existe (ex.: TikTok antes do
    # dispatch): --publication tiktok:

    # Vídeo agendado e depois cancelado/suspenso (tubarão 11/12, lua 12/12):
    # --cancelled-for marca a linha como cancelled mantendo o horário
    # original do agendamento; a URL pode ficar vazia.
    # Voz e avatar vão para Script.metadata_json (--voice/--avatar):
    #   vaca: --voice "Voice A (avocado_v2:vdc_5723_pt_br, placeholder)"
    #         --avatar "avatar oficial Zunto (círculo)"
    #   tubarão/lua: --voice "original ViralPanel (pt-BR-AntonioNeural)"

    python scripts/backfill_manual_publications.py ... --dry-run

Idempotente: rodar de novo não duplica nada (reutiliza o Asset pelo
``file_path`` e o upsert de ``record_publication`` não duplica linhas).
Usa SOMENTE os dados passados nos argumentos — nada é inventado.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

# Permite rodar de qualquer cwd: garante que src/ do repo esteja no path.
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

PLATFORMS = ("tiktok", "instagram", "youtube", "facebook")
SAO_PAULO = ZoneInfo("America/Sao_Paulo")


def parse_instant(value: str) -> datetime:
    """ISO 8601; sem fuso, assume America/Sao_Paulo."""
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=SAO_PAULO)
    return dt


def parse_publication(raw: str) -> tuple[str, str | None]:
    platform, sep, url = raw.partition(":")
    if not sep or platform not in PLATFORMS:
        raise ValueError(
            f"publicação inválida: {raw!r} (use plataforma:url, "
            f"plataformas: {', '.join(PLATFORMS)})"
        )
    url = url.strip() or None
    return platform, url


def probe_duration(video: Path) -> float | None:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None
    try:
        out = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(video)],
            capture_output=True, text=True, timeout=30,
        )
        return float(out.stdout.strip()) if out.stdout.strip() else None
    except Exception:
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video-file", required=True, help="MP4 do vídeo.")
    parser.add_argument("--title", required=True)
    parser.add_argument("--hook", default="")
    parser.add_argument("--script-text", default="")
    parser.add_argument("--script-text-file", default="",
                        help="Arquivo com a narração/roteiro (em vez de --script-text).")
    parser.add_argument("--source-url", required=True,
                        help="Primeira URL pública conhecida do vídeo "
                        "(vira SourceVideo.url, única).")
    parser.add_argument("--published-at", default="",
                        help="ISO 8601 da publicação (ex.: 2026-12-10T12:00:00-03:00).")
    parser.add_argument("--scheduled-for", default="",
                        help="ISO 8601 do agendamento (em vez de --published-at).")
    parser.add_argument("--cancelled-for", default="",
                        help="ISO 8601 do agendamento original cancelado/suspenso "
                        "(em vez de --published-at/--scheduled-for; a linha "
                        "fica com status cancelled mantendo o horário).")
    parser.add_argument("--voice", default="",
                        help="Voz da narração (vai para Script.metadata_json).")
    parser.add_argument("--avatar", default="",
                        help="Avatar/selo usado (vai para Script.metadata_json).")
    parser.add_argument("--publication", action="append", default=[],
                        help="plataforma:url (repetir por plataforma; URL pode "
                        "ficar vazia se agendado e ainda sem URL).")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    video = Path(args.video_file)
    result: dict = {"video": str(video), "dry_run": args.dry_run}
    try:
        if not video.exists():
            result.update({"success": False, "error": f"Arquivo não encontrado: {video}"})
            print(json.dumps(result, ensure_ascii=False))
            return 1
        if sum(bool(x) for x in (args.published_at, args.scheduled_for, args.cancelled_for)) != 1:
            result.update({"success": False,
                           "error": "Informe exatamente um: --published-at, "
                           "--scheduled-for ou --cancelled-for."})
            print(json.dumps(result, ensure_ascii=False))
            return 1
        if not args.publication:
            result.update({"success": False, "error": "Informe ao menos um --publication."})
            print(json.dumps(result, ensure_ascii=False))
            return 1

        try:
            pubs = [parse_publication(p) for p in args.publication]
        except ValueError as exc:
            result.update({"success": False, "error": str(exc)})
            print(json.dumps(result, ensure_ascii=False))
            return 1

        if args.published_at:
            status = "published"
            instant = parse_instant(args.published_at)
        elif args.scheduled_for:
            status = "scheduled"
            instant = parse_instant(args.scheduled_for)
        else:
            status = "cancelled"
            instant = parse_instant(args.cancelled_for)
        published_at = instant if status == "published" else None
        # Cancelado mantém o horário do agendamento original em scheduled_for.
        scheduled_for = instant if status in ("scheduled", "cancelled") else None
        for platform, url in pubs:
            if status == "published" and not url:
                result.update({"success": False,
                               "error": f"publicação {platform} sem URL não pode ser 'published'."})
                print(json.dumps(result, ensure_ascii=False))
                return 1

        script_text = args.script_text
        if args.script_text_file:
            script_text = Path(args.script_text_file).read_text(encoding="utf-8").strip()
        duration = probe_duration(video)

        if args.dry_run:
            result.update({
                "success": True,
                "status": status,
                "instant": instant.isoformat(),
                "publications": [{"platform": p, "url": u} for p, u in pubs],
                "duration_seconds": duration,
            })
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0

        from viralpanel.database import SessionLocal
        from viralpanel.publishing.record import (
            ensure_manual_asset_chain,
            record_publication,
        )

        with SessionLocal() as db:
            asset = ensure_manual_asset_chain(
                db,
                video_file=video,
                title=args.title,
                hook=args.hook or None,
                script_text=script_text or None,
                source_url=args.source_url,
                duration_seconds=duration,
                voice=args.voice or None,
                avatar=args.avatar or None,
            )
            rows = []
            for platform, url in pubs:
                pub = record_publication(
                    db,
                    asset,
                    platform,
                    status=status,
                    url=url,
                    published_at=published_at,
                    scheduled_for=scheduled_for,
                )
                rows.append({
                    "platform": platform,
                    "url": url,
                    "status": status,
                    "publication_id": pub.id if pub else None,
                })
            db.commit()
            result.update({
                "success": True,
                "status": status,
                "asset_id": asset.id,
                "publications": rows,
            })
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:  # noqa: BLE001 - o script imprime o erro e sai 1
        result.update({"success": False, "error": f"{exc.__class__.__name__}: {exc}"})
        print(json.dumps(result, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
