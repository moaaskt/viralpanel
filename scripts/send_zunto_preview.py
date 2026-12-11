"""Envia a prévia de um vídeo de teste Zunto! ao Telegram do Moacir.

Mensagem de texto (fato/fonte/verificação) primeiro, depois o vídeo.
Não publica em nenhuma plataforma — só prévia. Não commitar.

Uso:
    python scripts/send_zunto_preview.py --run-dir /caminho/run \
        --video /caminho/zunto-tema-teste.mp4 --title "Cavalo-marinho"
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from viralpanel.telegram.client import TelegramClient  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--video", required=True)
    ap.add_argument("--title", required=True)
    args = ap.parse_args()

    run_dir = Path(args.run_dir)
    roteiro = json.loads((run_dir / "roteiro.json").read_text(encoding="utf-8"))
    words = json.loads((run_dir / "narration.words.json").read_text(encoding="utf-8"))
    n_words = len(words.get("words", []))

    from viralpanel.studio.voice import probe_duration

    duration = probe_duration(Path(args.video))
    claims = roteiro.get("factual_claims", [])
    claim_lines = []
    for c in claims:
        claim_lines.append(
            f"✅ <b>FATO:</b> {html.escape(c.get('claim', ''))}\n"
            f"🔗 <b>FONTE:</b> {html.escape(c.get('source_reference', ''))}\n"
            f"✔️ <b>VERIFICAÇÃO:</b> {html.escape(c.get('verification_status', ''))}"
        )
    narration = html.escape(roteiro.get("full_text", ""))

    text = (
        "🧪 <b>PRÉVIA DE TESTE — ZUNTO! (não publicado)</b>\n\n"
        f"🎬 <b>{html.escape(args.title)}</b>\n"
        f"❓ <b>Gancho:</b> {html.escape(roteiro.get('hook', ''))}\n\n"
        f"📜 <b>Narração:</b>\n{narration}\n\n"
        + "\n\n".join(claim_lines)
        + f"\n\n❓ <b>PERGUNTA FINAL:</b> {html.escape(roteiro.get('cta', ''))}\n"
        f"⏱️ Duração: {duration:.1f}s | "
        f"Legendas: palavra por palavra ({n_words} timestamps) | Área segura: 250–1400"
    )

    client = TelegramClient()
    msg = client.send_message(text)
    msg_id = msg.get("result", {}).get("message_id")
    print(f"TEXT message_id={msg_id}")

    video = client.send_video(Path(args.video), caption=f"🎬 Prévia de teste — {args.title} (ZUNTO!, não publicado)")
    vid_id = video.get("result", {}).get("message_id")
    print(f"VIDEO message_id={vid_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
