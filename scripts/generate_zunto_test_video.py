"""Gera um vídeo de teste Zunto! end-to-end sem banco de dados.

Caminho de produção: roteiro (Gemini + FactVerifier) -> narração (Edge-TTS)
-> avatar -> legendas ASS -> render 9:16 (ReactionVideoRenderer).

Uso:
    python scripts/generate_zunto_test_video.py \
        --slug cavalo-marinho \
        --topic "O cavalo-marinho macho que engravida" \
        --keywords "cavalo-marinho,cavalo marinho" \
        --fact "O cavalo-marinho macho engravida: a fêmea deposita os ovos na bolsa incubadora do macho, onde são fertilizados e carregados por 2 a 4 semanas até nascerem dezenas a mil filhotes." \
        --source "NOAA Ocean Service (oceanservice.noaa.gov/facts/seahorse.html)" \
        --scene /caminho/cena-meme.mp4 \
        --run-dir /caminho/run \
        --out /caminho/zunto-cavalo-marinho-teste.mp4

Não commitar: script de apoio para testes manuais.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from viralpanel.media.transcriber import TranscriptionResult  # noqa: E402
from viralpanel.scripting.zunto import create_zunto_script_writer, load_default_zunto_profile  # noqa: E402
from viralpanel.studio.avatar import AudioReactiveAvatarAnimator  # noqa: E402
from viralpanel.studio.renderer import (  # noqa: E402
    ReactionCompositionSpec,
    ReactionVideoRenderer,
    StudioRenderRequest,
)
from viralpanel.studio.subtitles import SubtitleJobConfig, generate_subtitles  # noqa: E402
from viralpanel.studio.voice import FallbackVoiceSynthesizer  # noqa: E402


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def _clean_narration(text: str) -> str:
    """Remove direções de cena entre colchetes (ex.: [OLHOS ESBUGALHADOS]).

    O roteirista às vezes as embute na narração e o TTS as leria em voz alta
    (mesmo defeito corrigido à mão no vídeo da Lua). Também colapsa espaços.
    """
    text = re.sub(r"\[[^\]]*\]", "", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _topic_match(text: str, keywords: list[str]) -> bool:
    hay = _norm(text)
    return any(_norm(k) in hay for k in keywords)


def _generate_script(writer, transcription, fallback_context, keywords):
    """Gera o roteiro e rejeita saídas fora do tópico (até 3 tentativas)."""
    for attempt in range(1, 4):
        candidate = writer.generate(transcription, fallback_context=fallback_context)
        haystack = f"{candidate.hook} {candidate.body} {candidate.full_text}"
        if _topic_match(haystack, keywords):
            return candidate
        print(
            f"AVISO: tentativa {attempt} fugiu do tópico "
            f"(hook={candidate.hook!r}); tentando de novo...",
            file=sys.stderr,
        )
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--slug", required=True)
    ap.add_argument("--topic", required=True)
    ap.add_argument("--keywords", required=True, help="palavras-chave separadas por vírgula")
    ap.add_argument("--fact", required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--scene", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--narration-file", default=None,
                    help="usa este texto como narração (pula a geração do roteiro)")
    ap.add_argument("--roteiro-file", default=None,
                    help="roteiro.json existente para o resumo (com --narration-file)")
    args = ap.parse_args()

    run_dir = Path(args.run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    scene_path = Path(args.scene)
    if not scene_path.exists():
        print(f"ERRO: cena não encontrada: {scene_path}", file=sys.stderr)
        return 2

    keywords = [k.strip() for k in args.keywords.split(",") if k.strip()]

    # 1. Roteiro com tópico imposto + FactVerifier (regra 5).
    profile = load_default_zunto_profile()
    profile.cfg["discovery"]["topic_rotation"] = [args.topic]
    writer = create_zunto_script_writer(profile)
    transcription = TranscriptionResult(text="", language="pt", segments=[])
    fallback_context = (
        f"Tópico: {args.topic}\n"
        f"Fato verificado em fonte confiável: {args.fact}\n"
        f"Fonte confiável: {args.source}"
    )

    # Com --narration-file, pula a geração e usa o roteiro existente.
    if args.narration_file:
        roteiro_path = Path(args.roteiro_file) if args.roteiro_file else run_dir / "roteiro.json"
        roteiro = json.loads(roteiro_path.read_text(encoding="utf-8"))
        narration_text = _clean_narration(Path(args.narration_file).read_text(encoding="utf-8"))
        roteiro["full_text"] = narration_text
        roteiro["narration_corrected"] = True
        if roteiro.get("profile_data"):
            roteiro["profile_data"]["full_narration"] = " ".join(narration_text.split())
        # Re-verifica as afirmações (corrigidas) com o FactVerifier do pipeline.
        verifier = next(
            (getattr(w, "verifier", None) for w in getattr(writer, "writers", [])),
            None,
        )
        if verifier is not None:
            for fc in roteiro.get("factual_claims", []):
                res = verifier.verify(fc.get("claim", ""), fc.get("source_reference"))
                fc["verification_status"] = (
                    "verified" if res.get("verdict") == "confirmed" else "unverified"
                )
                fc["verification_notes"] = res.get("notes", "")
        (run_dir / "roteiro.json").write_text(
            json.dumps(roteiro, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (run_dir / "narration.txt").write_text(narration_text, encoding="utf-8")
        generated = None
    else:
        generated = _generate_script(writer, transcription, fallback_context, keywords)
        if generated is None:
            print("ERRO: roteiro fora do tópico após 3 tentativas.", file=sys.stderr)
            return 3
        narration_text = _clean_narration(generated.full_text)
        roteiro = {
            "hook": generated.hook,
            "body": generated.body,
            "closing_thought": generated.closing_thought,
            "cta": generated.cta,
            "full_text": narration_text,
            "factual_claims": [
                {
                    "claim": c.claim,
                    "source_reference": c.source_reference,
                    "verification_status": c.verification_status,
                }
                for c in generated.factual_claims
            ],
            "profile_data": generated.profile_data,
        }
        (run_dir / "roteiro.json").write_text(
            json.dumps(roteiro, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (run_dir / "narration.txt").write_text(narration_text, encoding="utf-8")

    # 2. Narração Edge-TTS (voz padrão; corta o silêncio final — regra 2).
    # FallbackVoiceSynthesizer é o caminho de produção: tenta primeiro o
    # DirectEdgeTTSVoiceSynthesizer (WebSocket stdlib, funciona atrás do proxy).
    voice = FallbackVoiceSynthesizer()
    narration_wav = run_dir / "narration.wav"
    narration_wav, voice_duration = voice.synthesize(narration_text, narration_wav)
    words = voice.last_word_timestamps or []
    (run_dir / "narration.words.json").write_text(
        json.dumps({"words": words}, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # 3. Avatar.
    animator = AudioReactiveAvatarAnimator()
    avatar_path = run_dir / "avatar.mp4"
    avatar_path, _avatar_duration = animator.generate_avatar_video(narration_wav, avatar_path)

    # 4. Legendas ASS word-by-word.
    subs_path = run_dir / "subs.ass"
    generate_subtitles(
        SubtitleJobConfig(
            script_text=narration_text,
            total_duration=voice_duration,
            output_path=subs_path,
            timing_mode="word_timestamp_aligned" if words else "proportional_character_estimate",
            word_timestamps=words or None,
        )
    )

    # 5. Render 9:16 com timeout de 600s (não muda o default de 180s).
    renderer = ReactionVideoRenderer()
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    final_path, final_duration = renderer.render_from_request(
        StudioRenderRequest(
            run_id=args.slug,
            source_video_path=scene_path,
            avatar_video_path=avatar_path,
            voice_audio_path=narration_wav,
            ass_subtitle_path=subs_path,
            output_path=out_path,
            voice_duration=voice_duration,
            composition=ReactionCompositionSpec(timeout_seconds=600),
            hook_text=roteiro.get("hook"),
            cta_text=roteiro.get("cta"),
        )
    )

    summary = {
        "slug": args.slug,
        "topic": args.topic,
        "fact": args.fact,
        "source": args.source,
        "hook": roteiro.get("hook"),
        "audience_question": roteiro.get("cta"),
        "verification": [
            {"claim": c.get("claim"), "status": c.get("verification_status"), "source": c.get("source_reference")}
            for c in roteiro.get("factual_claims", [])
        ],
        "narration_duration_s": voice_duration,
        "final_video": str(final_path),
        "final_duration_s": final_duration,
        "word_timestamps": len(words),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
