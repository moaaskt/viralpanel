import asyncio
import hashlib
import json
import logging
import shutil
import subprocess
import wave
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from viralpanel.config import get_settings

logger = logging.getLogger(__name__)


def compute_file_sha256(path: Path) -> str:
    """Calcula o hash SHA-256 de um arquivo em blocos de 64KB."""
    digest = hashlib.sha256()
    with open(path, "rb") as file_handle:
        while chunk := file_handle.read(65536):
            digest.update(chunk)
    return digest.hexdigest()


def _normalize_sha256(value: str | None) -> str | None:
    if value is None or not isinstance(value, str):
        return None
    cleaned = value.strip()
    if cleaned.startswith("sha256:"):
        cleaned = cleaned[len("sha256:") :]
    return cleaned.lower()


def load_and_validate_word_timestamps(
    sidecar_path: Path,
    expected_text: str | None = None,
    expected_duration: float | None = None,
    expected_audio_path: Path | None = None,
) -> list[dict] | None:
    """Valida e carrega timestamps de fala de um arquivo sidecar .words.json.

    Verifica integridade estrutural, text_hash, audio_hash e coerência de duração.
    Retorna None com log de aviso se qualquer validação falhar, acionando fallback proporcional.
    """
    sidecar = Path(sidecar_path)
    if not sidecar.is_file():
        return None

    try:
        raw_text = sidecar.read_text(encoding="utf-8")
        if not raw_text.strip():
            logger.warning("Sidecar %s está vazio. Acionando fallback proporcional.", sidecar)
            return None
        data = json.loads(raw_text)
    except Exception as exc:
        logger.warning("Erro ao ler sidecar %s: %s. Acionando fallback proporcional.", sidecar, exc)
        return None

    if isinstance(data, list):
        timestamps = data
        stored_duration = None
        stored_text_hash = None
        stored_audio_hash = None
    elif isinstance(data, dict):
        timestamps = data.get("timestamps")
        stored_duration = data.get("audio_duration_sec")
        stored_text_hash = _normalize_sha256(data.get("text_hash"))
        stored_audio_hash = _normalize_sha256(data.get("audio_hash"))
    else:
        logger.warning("Sidecar %s possui formato JSON inválido. Acionando fallback proporcional.", sidecar)
        return None

    if not isinstance(timestamps, list) or len(timestamps) == 0:
        logger.warning("Sidecar %s possui lista de timestamps vazia ou inválida. Acionando fallback proporcional.", sidecar)
        return None

    if expected_text is not None and stored_text_hash is not None:
        expected_text_hash = hashlib.sha256(expected_text.encode("utf-8")).hexdigest().lower()
        if stored_text_hash != expected_text_hash:
            logger.warning(
                "Sidecar %s possui text_hash divergente do roteiro esperado. "
                "Descartando sidecar e acionando fallback proporcional.",
                sidecar,
            )
            return None

    if expected_audio_path is not None and stored_audio_hash is not None:
        audio_p = Path(expected_audio_path)
        if audio_p.is_file():
            actual_audio_hash = compute_file_sha256(audio_p).lower()
            if stored_audio_hash != actual_audio_hash:
                logger.warning(
                    "Sidecar %s possui audio_hash divergente do áudio real. "
                    "Descartando sidecar e acionando fallback proporcional.",
                    sidecar,
                )
                return None

    if expected_duration is not None and stored_duration is not None:
        try:
            dur_diff = abs(float(expected_duration) - float(stored_duration))
        except (TypeError, ValueError):
            logger.warning("Sidecar %s possui audio_duration_sec inválido. Acionando fallback.", sidecar)
            return None
        if dur_diff > 0.15:
            logger.warning(
                "Divergência temporal excessiva no sidecar %s (%.3fs vs %.3fs). "
                "Descartando sidecar e acionando fallback proporcional.",
                sidecar,
                float(stored_duration),
                float(expected_duration),
            )
            return None

    validated: list[dict] = []
    for item in timestamps:
        if not isinstance(item, dict):
            logger.warning("Item inválido no sidecar %s. Acionando fallback.", sidecar)
            return None
        if "word" not in item or "start" not in item or "end" not in item:
            logger.warning("Campos obrigatórios ausentes em item do sidecar %s. Acionando fallback.", sidecar)
            return None
        try:
            start_val = float(item["start"])
            end_val = float(item["end"])
        except (TypeError, ValueError):
            logger.warning("Timestamps não numéricos no sidecar %s. Acionando fallback.", sidecar)
            return None
        if start_val < 0.0 or end_val <= start_val:
            logger.warning("Intervalo temporal inválido no sidecar %s (%s..%s). Acionando fallback.", sidecar, start_val, end_val)
            return None
        validated.append(item)

    return validated


def probe_duration(media_path: Path) -> float:
    """Retorna a duração em segundos de um arquivo de áudio/vídeo usando ffprobe."""
    if not media_path.exists():
        return 0.0
    if shutil.which("ffprobe") is None:
        return 1.0
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(media_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(proc.stdout or "{}")
    return float(data.get("format", {}).get("duration", 0.0))


# Regra Zunto (2026-12-11): o vídeo termina quando a narração termina — sem
# silêncio final. O filtro inverte o áudio, apara o silêncio do início (que é
# o FIM do original) e inverte de volta. O início do áudio não é tocado, então
# os word timestamps da narração continuam válidos.
TRAILING_SILENCE_THRESHOLD_DB: int = -50
TRAILING_SILENCE_KEEP_SEC: float = 0.1


def trailing_silence_trim_filter(
    threshold_db: int = TRAILING_SILENCE_THRESHOLD_DB,
    keep_sec: float = TRAILING_SILENCE_KEEP_SEC,
) -> str:
    """Filtro FFmpeg que apara o silêncio do FIM do áudio (mantém ~keep_sec)."""
    return (
        "areverse,"
        f"silenceremove=start_periods=1:start_threshold={threshold_db}dB:start_silence={keep_sec},"
        "areverse"
    )


def trim_trailing_silence(
    audio_path: Path,
    threshold_db: int = TRAILING_SILENCE_THRESHOLD_DB,
    keep_sec: float = TRAILING_SILENCE_KEEP_SEC,
) -> float:
    """Apara o silêncio final de um arquivo de áudio in-place via FFmpeg.

    Retorna a nova duração em segundos. Levanta RuntimeError se o FFmpeg não
    estiver disponível ou se o áudio ficar vazio (todo silêncio).
    """
    audio_path = Path(audio_path)
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("FFmpeg é obrigatório para aparar o silêncio final.")
    tmp_path = audio_path.with_suffix(".trim.temp.wav")
    try:
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(audio_path),
                "-af",
                trailing_silence_trim_filter(threshold_db, keep_sec),
                str(tmp_path),
            ],
            check=True,
            capture_output=True,
            timeout=60,
        )
        shutil.move(str(tmp_path), str(audio_path))
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
    duration = probe_duration(audio_path)
    if duration <= 0.0:
        raise RuntimeError(f"Áudio ficou vazio após aparar o silêncio final: {audio_path}")
    return duration


# Regra Coragem (2026-12-11): pausas na narração são só respiração natural —
# no máximo MAX_INTERNAL_PAUSE_SEC. Silêncios internos maiores são comprimidos
# para esse teto e os word timestamps são deslocados junto, para as legendas
# continuarem sincronizadas. O silêncio final já é tratado por
# trim_trailing_silence (0,1s) e não entra aqui.
MAX_INTERNAL_PAUSE_SEC: float = 0.3
PAUSE_DETECT_THRESHOLD_DB: int = -50
PAUSE_DETECT_MIN_DURATION_SEC: float = 0.3


def detect_silences(
    audio_path: Path,
    threshold_db: int = PAUSE_DETECT_THRESHOLD_DB,
    min_duration: float = PAUSE_DETECT_MIN_DURATION_SEC,
) -> list[tuple[float, float]]:
    """Detecta intervalos de silêncio com ffmpeg silencedetect.

    Retorna [(start, end), ...] em segundos. Um silêncio que segue até o fim
    do arquivo é fechado com a duração total do áudio.
    """
    audio_path = Path(audio_path)
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("FFmpeg é obrigatório para detectar silêncios.")
    proc = subprocess.run(
        [
            "ffmpeg",
            "-i",
            str(audio_path),
            "-af",
            f"silencedetect=noise={threshold_db}dB:d={min_duration}",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    silences: list[tuple[float, float]] = []
    pending_start: float | None = None
    for line in (proc.stderr or "").splitlines():
        line = line.strip()
        if "silence_start:" in line:
            try:
                pending_start = float(line.split("silence_start:", 1)[1].strip())
            except ValueError:
                pending_start = None
        elif "silence_end:" in line and pending_start is not None:
            try:
                end = float(line.split("silence_end:", 1)[1].split("|")[0].strip())
            except ValueError:
                pending_start = None
                continue
            if end > pending_start:
                silences.append((pending_start, end))
            pending_start = None
    if pending_start is not None:
        total = probe_duration(audio_path)
        if total > pending_start:
            silences.append((pending_start, total))
    return silences


def _removed_before(t: float, silences: list[tuple[float, float]], keep_sec: float) -> float:
    """Quanto de silêncio comprimido existe antes do instante ``t``.

    De cada silêncio [a, b] mantém-se só o trecho [a, a+keep_sec]; o resto é
    removido. Para um instante dentro de um silêncio, conta só a parte dele
    que já passou do teto.
    """
    removed = 0.0
    for start, end in silences:
        if start >= t:
            break
        removed += max(0.0, min(end, t) - (start + keep_sec))
    return removed


def adjust_word_timestamps_for_pause_compression(
    words: list[dict],
    silences: list[tuple[float, float]],
    keep_sec: float = MAX_INTERNAL_PAUSE_SEC,
) -> list[dict]:
    """Desloca word timestamps conforme os silêncios comprimidos.

    Cada timestamp perde o total de silêncio removido antes dele. Palavras
    nunca caem dentro de um silêncio (não há fala neles); o clamp garante
    start <= end e ordem monotônica.
    """
    adjusted: list[dict] = []
    last_end = 0.0
    for word in words:
        start = max(0.0, float(word["start"]) - _removed_before(float(word["start"]), silences, keep_sec))
        end = max(start, float(word["end"]) - _removed_before(float(word["end"]), silences, keep_sec))
        start = max(last_end, start)
        end = max(start, end)
        new_word = dict(word)
        new_word["start"] = round(start, 4)
        new_word["end"] = round(end, 4)
        if "duration" in new_word:
            new_word["duration"] = round(max(0.0, end - start), 4)
        adjusted.append(new_word)
        last_end = end
    return adjusted


def compress_long_pauses(
    audio_path: Path,
    words: list[dict] | None = None,
    max_pause_sec: float = MAX_INTERNAL_PAUSE_SEC,
    threshold_db: int = PAUSE_DETECT_THRESHOLD_DB,
) -> tuple[float, list[dict] | None]:
    """Comprime silêncios internos maiores que ``max_pause_sec`` para esse teto, in-place.

    Mantém os primeiros ``max_pause_sec`` de cada pausa (respiração natural) e
    remove o resto, com o mesmo corte aplicado ao áudio. Retorna
    (nova_duração, timestamps_ajustados). Sem pausas longas, não reescreve o
    arquivo e devolve os timestamps intactos. Levanta RuntimeError se o
    FFmpeg não estiver disponível ou o áudio ficar vazio.
    """
    audio_path = Path(audio_path)
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("FFmpeg é obrigatório para comprimir pausas longas.")
    duration = probe_duration(audio_path)
    if duration <= 0.0:
        raise RuntimeError(f"Áudio vazio ou inválido: {audio_path}")
    silences = detect_silences(audio_path, threshold_db=threshold_db, min_duration=max_pause_sec)
    long_silences = [(s, e) for (s, e) in silences if (e - s) > max_pause_sec]
    if not long_silences:
        return duration, words

    # Segmentos a manter: [0, a1+tet] [b1, a2+tet] ... [bn, fim].
    segments: list[tuple[float, float]] = []
    cursor = 0.0
    for start, end in long_silences:
        keep_end = min(start + max_pause_sec, end)
        if keep_end > cursor:
            segments.append((cursor, keep_end))
        cursor = max(cursor, end)
    if cursor < duration:
        segments.append((cursor, duration))
    segments = [(round(s, 3), round(e, 3)) for (s, e) in segments if e - s > 0.01]
    if not segments:
        raise RuntimeError(f"Nenhum segmento de áudio restante após comprimir pausas: {audio_path}")

    filter_parts: list[str] = []
    concat_inputs: list[str] = []
    for idx, (seg_start, seg_end) in enumerate(segments):
        filter_parts.append(
            f"[0:a]atrim=start={seg_start}:end={seg_end},asetpts=PTS-STARTPTS[s{idx}]"
        )
        concat_inputs.append(f"[s{idx}]")
    filter_parts.append(
        f"{''.join(concat_inputs)}concat=n={len(segments)}:v=0:a=1[aout]"
    )
    tmp_path = audio_path.with_suffix(".pauses.temp.wav")
    try:
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(audio_path),
                "-filter_complex",
                ";".join(filter_parts),
                "-map",
                "[aout]",
                "-ac",
                "1",
                "-ar",
                "24000",
                str(tmp_path),
            ],
            check=True,
            capture_output=True,
            timeout=120,
        )
        shutil.move(str(tmp_path), str(audio_path))
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)

    new_duration = probe_duration(audio_path)
    if new_duration <= 0.0:
        raise RuntimeError(f"Áudio ficou vazio após comprimir pausas: {audio_path}")
    adjusted = (
        adjust_word_timestamps_for_pause_compression(words, long_silences, keep_sec=max_pause_sec)
        if words
        else None
    )
    return new_duration, adjusted


class BaseVoiceSynthesizer(ABC):
    last_word_timestamps: list[dict] | None = None

    @abstractmethod
    def synthesize(
        self,
        text: str,
        output_path: Path,
        speaker_wav: Path | None = None,
    ) -> tuple[Path, float]:
        """Sintetiza o texto em arquivo WAV e retorna (caminho, duracao_segundos)."""
        raise NotImplementedError


class XTTSVoiceSynthesizer(BaseVoiceSynthesizer):
    """Integração com Coqui XTTS v2 para clonagem de voz."""

    def __init__(
        self,
        model_name: str = "tts_models/multilingual/multi-dataset/xtts_v2",
        language: str = "pt",
        default_speaker_wav: Path | str | None = None,
    ):
        self.model_name = model_name
        self.language = language
        self.default_speaker_wav = Path(default_speaker_wav) if default_speaker_wav else None
        self._tts = None
        self.last_word_timestamps: list[dict] | None = None

    def _load(self):
        if self._tts is None:
            from TTS.api import TTS  # import tardio para dependência opcional pesada

            self._tts = TTS(self.model_name)
        return self._tts

    def synthesize(
        self,
        text: str,
        output_path: Path,
        speaker_wav: Path | None = None,
    ) -> tuple[Path, float]:
        self.last_word_timestamps = None
        output_path.with_suffix(".words.json").unlink(missing_ok=True)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        ref_wav = speaker_wav or self.default_speaker_wav
        tts = self._load()
        kwargs: dict = {"text": text, "file_path": str(output_path), "language": self.language}
        if ref_wav and Path(ref_wav).exists():
            kwargs["speaker_wav"] = str(ref_wav)
        tts.tts_to_file(**kwargs)
        return output_path, probe_duration(output_path)


class MockVoiceSynthesizer(BaseVoiceSynthesizer):
    """Gera áudio WAV sintético via FFmpeg lavfi com duração proporcional às palavras."""

    def __init__(self, words_per_second: float = 3.0, min_duration: float = 1.5, max_duration: float = 15.0):
        self.words_per_second = words_per_second
        self.min_duration = min_duration
        self.max_duration = max_duration
        self.last_word_timestamps: list[dict] | None = None

    def estimate_duration(self, text: str) -> float:
        words = max(len(text.split()), 1)
        raw = words / max(self.words_per_second, 0.5)
        return round(min(max(raw, self.min_duration), self.max_duration), 2)

    def synthesize(
        self,
        text: str,
        output_path: Path,
        speaker_wav: Path | None = None,
    ) -> tuple[Path, float]:
        self.last_word_timestamps = None
        output_path.with_suffix(".words.json").unlink(missing_ok=True)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        duration = self.estimate_duration(text)
        if shutil.which("ffmpeg"):
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    f"sine=frequency=320:duration={duration}",
                    "-ac",
                    "1",
                    "-ar",
                    "24000",
                    str(output_path),
                ],
                check=True,
                capture_output=True,
                timeout=60,
            )
            actual = probe_duration(output_path) or duration
            return output_path, round(actual, 2)

        sample_rate = 24000
        num_frames = int(duration * sample_rate)
        with wave.open(str(output_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(b"\x00\x00" * num_frames)
        return output_path, duration


class EdgeTTSVoiceSynthesizer(BaseVoiceSynthesizer):
    """Síntese de voz neural ultra-realista pt-BR via edge-tts com normalização loudnorm."""

    def __init__(self, voice: str | None = None, rate: str | None = None):
        settings = get_settings()
        self.voice = voice or settings.edge_tts_voice
        self.rate = rate or settings.edge_tts_rate
        self.last_word_timestamps: list[dict] | None = None

    def _fetch_audio(self, text: str, temp_mp3: Path) -> list[dict]:
        """Busca o MP3 via edge-tts (aiohttp). Retorna os word timestamps."""
        import edge_tts

        word_timestamps: list[dict] = []

        async def _run():
            communicate = edge_tts.Communicate(
                text,
                self.voice,
                rate=self.rate,
                boundary="WordBoundary",
            )
            with open(temp_mp3, "wb") as mp3_file:
                async for chunk in communicate.stream():
                    chunk_type = chunk.get("type")
                    if chunk_type == "audio":
                        mp3_file.write(chunk["data"])
                    elif chunk_type == "WordBoundary":
                        start_sec = float(chunk["offset"]) / 10_000_000.0
                        dur_sec = float(chunk["duration"]) / 10_000_000.0
                        end_sec = start_sec + dur_sec
                        word_timestamps.append({
                            "word": str(chunk["text"]),
                            "start": round(start_sec, 4),
                            "end": round(end_sec, 4),
                            "duration": round(dur_sec, 4),
                        })

        asyncio.run(_run())
        return word_timestamps

    def synthesize(
        self,
        text: str,
        output_path: Path,
        speaker_wav: Path | None = None,
    ) -> tuple[Path, float]:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        temp_mp3 = output_path.with_suffix(".edge.temp.mp3")
        sidecar_path = output_path.with_suffix(".words.json")

        # Limpeza preemptiva para impedir reuso de estado ou sidecar obsoleto
        self.last_word_timestamps = None
        sidecar_path.unlink(missing_ok=True)
        word_timestamps: list[dict] = []

        try:
            word_timestamps = self._fetch_audio(text, temp_mp3)

            if not shutil.which("ffmpeg"):
                raise RuntimeError("FFmpeg é obrigatório para converter a síntese Edge-TTS MP3 para WAV.")

            if temp_mp3.exists() and temp_mp3.stat().st_size > 0:
                subprocess.run(
                    [
                        "ffmpeg",
                        "-y",
                        "-i",
                        str(temp_mp3),
                        "-af",
                        f"loudnorm=I=-16:TP=-1.5:LRA=11,{trailing_silence_trim_filter()}",
                        "-ac",
                        "1",
                        "-ar",
                        "24000",
                        str(output_path),
                    ],
                    check=True,
                    capture_output=True,
                    timeout=60,
                )
            else:
                raise RuntimeError("Falha na síntese Edge-TTS: arquivo MP3 intermediário não foi gerado.")

            duration = probe_duration(output_path)
            if duration <= 0.0:
                raise RuntimeError(f"FFprobe retornou duração inválida ({duration}s) para {output_path}")

            # Regra Coragem: pausas internas maiores que 0,3s viram respiração
            # natural; os word timestamps são deslocados junto para as legendas
            # continuarem sincronizadas. O silêncio final já foi aparado acima.
            duration, word_timestamps = compress_long_pauses(output_path, word_timestamps)

            if word_timestamps:
                self.last_word_timestamps = word_timestamps
                metadata = {
                    "schema_version": "1.0",
                    "audio_file": output_path.name,
                    "audio_duration_sec": round(duration, 3),
                    "audio_hash": compute_file_sha256(output_path),
                    "text_hash": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                    "word_count": len(word_timestamps),
                    "timestamps": word_timestamps,
                }
                sidecar_path.write_text(
                    json.dumps(metadata, indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )
            else:
                logger.warning("Síntese Edge-TTS concluída sem eventos WordBoundary; fallback proporcional será usado.")

            return output_path, duration
        finally:
            if temp_mp3.exists():
                temp_mp3.unlink(missing_ok=True)


class DirectEdgeTTSVoiceSynthesizer(EdgeTTSVoiceSynthesizer):
    """Edge-TTS via WebSocket stdlib (edge_ws): funciona atrás do proxy MITM.

    O edge-tts (aiohttp) rejeita o handshake quando o proxy responde
    ``Connection: upgrade, close`` e fixa o SSL no bundle do certifi (sem o
    CA do proxy). Este caminho usa framing manual tolerante e o contexto SSL
    padrão (que honra SSL_CERT_FILE). Mesma voz, mesmo pós-processamento.
    """

    def _fetch_audio(self, text: str, temp_mp3: Path) -> list[dict]:
        from viralpanel.studio.edge_ws import synthesize_edge_tts

        mp3_bytes, word_timestamps = synthesize_edge_tts(
            text,
            voice=self.voice,
            rate=self.rate,
        )
        temp_mp3.write_bytes(mp3_bytes)
        return word_timestamps


class PreSynthesizedVoice(BaseVoiceSynthesizer):
    """Sintetizador que entrega cópias com verificação de integridade de um áudio WAV pré-sintetizado.

    Garante que múltiplos cenários compartilhem rigorosamente o mesmo áudio físico,
    eliminando variações de síntese e verificando formato, hash e texto solicitado.
    """

    def __init__(
        self,
        master_audio_path: Path,
        duration: float,
        sha256_hash: str,
        expected_text: str,
    ):
        self.master_audio_path = Path(master_audio_path).resolve()
        self.duration = float(duration)
        self.sha256_hash = sha256_hash
        self.expected_text = expected_text.strip()
        self.delivered_copies: list[dict[str, Any]] = []
        self.last_word_timestamps: list[dict] | None = None
        self._validate_master_wav()

    def _validate_master_wav(self) -> None:
        if not self.master_audio_path.exists():
            raise FileNotFoundError(f"Áudio mestre não encontrado em {self.master_audio_path}")

        raw_bytes = self.master_audio_path.read_bytes()
        if not (raw_bytes.startswith(b"RIFF") and b"WAVE" in raw_bytes[:16]):
            raise ValueError(f"O áudio mestre {self.master_audio_path} não possui cabeçalho RIFF/WAVE legítimo.")

        calc_hash = hashlib.sha256(raw_bytes).hexdigest()
        if calc_hash != self.sha256_hash:
            raise ValueError(
                f"Hash SHA-256 do áudio mestre ({calc_hash}) diverge do hash esperado ({self.sha256_hash})."
            )

        if shutil.which("ffprobe"):
            proc = subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "format=format_name:stream=codec_name",
                    "-of",
                    "json",
                    str(self.master_audio_path),
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            data = json.loads(proc.stdout or "{}")
            fmt = data.get("format", {}).get("format_name", "")
            streams = data.get("streams", [])
            codec = streams[0].get("codec_name", "") if streams else ""
            if "wav" not in fmt:
                raise ValueError(f"Formato FFprobe do áudio mestre não é WAV: {fmt}")
            if codec and "pcm" not in codec:
                raise ValueError(f"Codec do áudio mestre não é PCM: {codec}")

    def synthesize(
        self,
        text: str,
        output_path: Path,
        speaker_wav: Path | None = None,
    ) -> tuple[Path, float]:
        if text.strip() != self.expected_text:
            raise ValueError(
                f"Texto solicitado diverge do áudio pré-sintetizado mestre.\n"
                f"Esperado: {self.expected_text}\n"
                f"Recebido: {text.strip()}"
            )

        target = Path(output_path).resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        target_sidecar = target.with_suffix(".words.json")
        target_sidecar.unlink(missing_ok=True)
        self.last_word_timestamps = None

        shutil.copy2(self.master_audio_path, target)

        delivered_hash = hashlib.sha256(target.read_bytes()).hexdigest()
        if delivered_hash != self.sha256_hash:
            raise ValueError(f"Corrupção de integridade na entrega do áudio copiado para {target}")

        master_sidecar = self.master_audio_path.with_suffix(".words.json")
        if master_sidecar.is_file():
            validated_ts = load_and_validate_word_timestamps(
                master_sidecar,
                expected_text=text,
                expected_duration=self.duration,
                expected_audio_path=self.master_audio_path,
            )
            if validated_ts is not None:
                shutil.copy2(master_sidecar, target_sidecar)
                self.last_word_timestamps = validated_ts

        self.delivered_copies.append({
            "path": str(target),
            "sha256": delivered_hash,
            "duration": self.duration,
        })
        return target, self.duration


class FallbackVoiceSynthesizer(BaseVoiceSynthesizer):
    """Cadeia: XTTS v2 -> Edge-TTS direto (WebSocket stdlib) -> Edge-TTS (edge-tts/aiohttp) -> Mock."""

    def __init__(self, synthesizers: list[BaseVoiceSynthesizer] | None = None):
        self.last_word_timestamps: list[dict] | None = None
        if synthesizers is not None:
            self.synthesizers = synthesizers
        else:
            settings = get_settings()
            self.synthesizers = []

            # 1. XTTS v2 se configurado e com áudio de referência do criador presente
            if settings.tts_provider == "xtts" and settings.speaker_wav_path and Path(settings.speaker_wav_path).exists():
                try:
                    self.synthesizers.append(XTTSVoiceSynthesizer(default_speaker_wav=settings.speaker_wav_path))
                except Exception as e:
                    logger.warning("Falha ao inicializar XTTS: %s", e)

            # 2a. Edge-TTS direto via WebSocket stdlib (funciona atrás do proxy MITM)
            try:
                self.synthesizers.append(DirectEdgeTTSVoiceSynthesizer(voice=settings.edge_tts_voice, rate=settings.edge_tts_rate))
            except Exception as e:
                logger.warning("Falha ao inicializar Edge-TTS direto: %s", e)

            # 2b. Edge-TTS Neural pt-BR via edge-tts (padrão principal de alta fidelidade)
            try:
                self.synthesizers.append(EdgeTTSVoiceSynthesizer(voice=settings.edge_tts_voice, rate=settings.edge_tts_rate))
            except Exception as e:
                logger.warning("Falha ao inicializar Edge-TTS: %s", e)

            # 3. Mock apenas quando pipeline_mock_mode estiver explicitamente ativo
            if settings.pipeline_mock_mode:
                self.synthesizers.append(MockVoiceSynthesizer())
            elif not self.synthesizers:
                raise RuntimeError(
                    "Nenhum sintetizador de voz real pôde ser inicializado com PIPELINE_MOCK_MODE=false."
                )

    def synthesize(
        self,
        text: str,
        output_path: Path,
        speaker_wav: Path | None = None,
    ) -> tuple[Path, float]:
        self.last_word_timestamps = None
        errors = []
        for syn in self.synthesizers:
            name = syn.__class__.__name__
            try:
                logger.info("Tentando síntese de voz com %s...", name)
                out, dur = syn.synthesize(text, output_path, speaker_wav=speaker_wav)
                self.last_word_timestamps = getattr(syn, "last_word_timestamps", None)
                logger.info("Voz sintetizada com sucesso via %s (duração: %.2fs)", name, dur)
                return out, dur
            except Exception as exc:
                logger.warning("Falha no sintetizador %s: %s. Tentando próximo...", name, exc)
                errors.append(f"{name}: {exc}")

        raise RuntimeError(f"Todos os sintetizadores de voz falharam: {'; '.join(errors)}")


