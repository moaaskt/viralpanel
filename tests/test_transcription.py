from pathlib import Path

from viralpanel.media.transcriber import MockTranscriber, TranscriptionSegment, WhisperTranscriber


def test_mock_transcription_segments_ordered_with_timestamps():
    result = MockTranscriber().transcribe(Path("audio.wav"))
    assert result.text
    assert len(result.segments) >= 3
    starts = [s.start for s in result.segments]
    assert starts == sorted(starts)
    assert all(s.end > s.start for s in result.segments)
    assert result.to_timestamped_text().startswith("[000.00-003.00]")


def test_whisper_hallucination_filtering():
    wt = WhisperTranscriber()
    segments = [
        TranscriptionSegment(start=0.0, end=2.0, text="Legendas por Paulo Montenegro."),
        TranscriptionSegment(start=2.0, end=5.0, text="Se você quer mudar de vida, mude seus hábitos."),
        TranscriptionSegment(start=5.0, end=7.0, text="Inscreva-se no canal e curta!"),
        TranscriptionSegment(start=7.0, end=10.0, text="Amara.org subtitles by user"),
    ]
    filtered = wt._filter_hallucinations(segments)
    assert len(filtered) == 1
    assert filtered[0].text == "Se você quer mudar de vida, mude seus hábitos."



import subprocess

import numpy as np
import pytest

from viralpanel.media.transcriber import (
    TranscriptionResult,
    decode_audio_to_array,
)


def _make_tone_wav(path, duration=1.0, frequency=440):
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", f"sine=frequency={frequency}:duration={duration}",
            "-ar", "16000", "-ac", "1",
            str(path),
        ],
        check=True,
    )
    return path


def test_decode_audio_to_array_returns_16k_mono_float32(tmp_path):
    """O decode via FFmpeg entrega PCM mono 16 kHz float32 (o que o Whisper espera)."""
    wav = _make_tone_wav(tmp_path / "tone.wav", duration=1.0)
    arr = decode_audio_to_array(wav)
    assert isinstance(arr, np.ndarray)
    assert arr.dtype == np.float32
    assert 15000 <= len(arr) <= 17000  # ~1s a 16 kHz


def test_decode_audio_to_array_rejects_missing_and_corrupt(tmp_path):
    with pytest.raises(FileNotFoundError):
        decode_audio_to_array(tmp_path / "missing.wav")
    bad = tmp_path / "bad.wav"
    bad.write_bytes(b"not audio at all")
    with pytest.raises(RuntimeError, match="ffmpeg"):
        decode_audio_to_array(bad)


def test_whisper_transcriber_passes_numpy_array_not_path(tmp_path, monkeypatch):
    """Regressão (PyAV 19): faster-whisper 1.2.1 quebra com
    ``TypeError: open() got an unexpected keyword argument 'metadata_errors'``
    quando recebe o caminho do arquivo. O transcritor deve entregar um array
    numpy ao modelo, nunca o caminho."""
    captured = {}

    class FakeModel:
        def transcribe(self, audio, **kwargs):
            captured["audio"] = audio
            captured["kwargs"] = kwargs

            class Info:
                language = "pt"

            return ([], Info())

    wt = WhisperTranscriber()
    monkeypatch.setattr(wt, "_load", lambda: FakeModel())
    wav = _make_tone_wav(tmp_path / "tone.wav", duration=1.0)
    result = wt.transcribe(wav)

    audio = captured["audio"]
    assert isinstance(audio, np.ndarray)
    assert audio.dtype == np.float32
    assert len(audio) > 0
    assert captured["kwargs"]["language"] == "pt"
    assert result.text == ""
    assert result.segments == []


def test_whisper_transcriber_empty_audio_returns_empty_result(tmp_path, monkeypatch):
    """Áudio vazio (0 amostras) retorna resultado vazio sem chamar o modelo."""
    wt = WhisperTranscriber()
    monkeypatch.setattr(
        "viralpanel.media.transcriber.decode_audio_to_array",
        lambda path: np.array([], dtype=np.float32),
    )

    def _must_not_load():
        raise AssertionError("modelo não deve ser carregado para áudio vazio")

    monkeypatch.setattr(wt, "_load", _must_not_load)
    result = wt.transcribe(tmp_path / "any.wav")
    assert result.text == ""
    assert result.segments == []


def test_whisper_transcriber_real_model_no_pyav_error(tmp_path):
    """Integração com o modelo faster-whisper-small em cache: não pode
    levantar TypeError (metadata_errors) e deve devolver TranscriptionResult."""
    wav = _make_tone_wav(tmp_path / "tone.wav", duration=3.0)
    wt = WhisperTranscriber(model_size="small")
    result = wt.transcribe(wav)
    assert isinstance(result, TranscriptionResult)
    assert result.language == "pt"
