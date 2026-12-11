import hashlib
import json
import logging
from pathlib import Path
import shutil
import subprocess
import pytest
from viralpanel.studio.voice import (
    BaseVoiceSynthesizer,
    EdgeTTSVoiceSynthesizer,
    FallbackVoiceSynthesizer,
    MockVoiceSynthesizer,
    PreSynthesizedVoice,
    XTTSVoiceSynthesizer,
    adjust_word_timestamps_for_pause_compression,
    compress_long_pauses,
    compute_file_sha256,
    detect_silences,
    load_and_validate_word_timestamps,
    probe_duration,
    trailing_silence_trim_filter,
    trim_trailing_silence,
)


def test_mock_voice_synthesizer_generates_wav_proportional_to_text(tmp_path):
    synth = MockVoiceSynthesizer(words_per_second=4.0, min_duration=1.5, max_duration=10.0)
    short_out = tmp_path / "short.wav"
    long_out = tmp_path / "long.wav"

    p1, d1 = synth.synthesize("Foco total.", short_out)
    p2, d2 = synth.synthesize(" ".join(["Disciplina"] * 24), long_out)

    assert p1.exists() and p2.exists()
    assert d1 >= 1.4
    assert d2 > d1


def test_fallback_voice_synthesizer_advances_on_error(tmp_path):
    class FailingSynthesizer(BaseVoiceSynthesizer):
        def synthesize(self, text, output_path, speaker_wav=None):
            raise RuntimeError("TTS engine unreachable")

    target = tmp_path / "fallback.wav"
    chain = FallbackVoiceSynthesizer(synthesizers=[FailingSynthesizer(), MockVoiceSynthesizer()])
    out_path, dur = chain.synthesize("Teste de fallback de voz", target)

    assert out_path.exists()
    assert dur > 0


def test_fallback_voice_synthesizer_raises_when_all_fail(tmp_path):
    class FailingSynthesizer(BaseVoiceSynthesizer):
        def synthesize(self, text, output_path, speaker_wav=None):
            raise RuntimeError("TTS engine unreachable")

    target = tmp_path / "fail.wav"
    chain = FallbackVoiceSynthesizer(synthesizers=[FailingSynthesizer(), FailingSynthesizer()])
    with pytest.raises(RuntimeError, match="Todos os sintetizadores de voz falharam"):
        chain.synthesize("Teste", target)


def test_edge_tts_synthesizer_captures_word_boundary_and_persists_sidecar(tmp_path, monkeypatch):
    """Captura eventos WordBoundary (100ns -> segundos), preserva assinatura e grava sidecar com duplo hash."""
    captured_kwargs: dict = {}

    class FakeCommunicate:
        def __init__(self, text, voice, **kwargs):
            captured_kwargs["text"] = text
            captured_kwargs["voice"] = voice
            captured_kwargs.update(kwargs)

        async def stream(self):
            yield {"type": "audio", "data": b"ID3FAKEMPP3AUDIO"}
            yield {"type": "WordBoundary", "offset": 1_200_000, "duration": 3_300_000, "text": "Você"}
            yield {"type": "WordBoundary", "offset": 5_000_000, "duration": 2_500_000, "text": "sabia?"}

    monkeypatch.setattr("edge_tts.Communicate", FakeCommunicate)
    monkeypatch.setattr(shutil, "which", lambda cmd: "ffmpeg")

    def fake_run(cmd, *args, **kwargs):
        # A compressão de pausas chama silencedetect com saída "-" (não é arquivo).
        if cmd[-1] != "-":
            out_path = Path(cmd[-1])
            out_path.write_bytes(b"RIFFFAKEWAVEHEADER_FOR_TEST")
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr("viralpanel.studio.voice.probe_duration", lambda p: 1.25)

    out_wav = tmp_path / "narration.wav"
    text = "Você sabia?"
    synth = EdgeTTSVoiceSynthesizer(voice="pt-BR-AntonioNeural", rate="+0%")
    ret_path, ret_dur = synth.synthesize(text, out_wav)

    assert ret_path == out_wav
    assert ret_dur == 1.25
    assert captured_kwargs.get("boundary") == "WordBoundary"
    assert synth.last_word_timestamps == [
        {"word": "Você", "start": 0.12, "end": 0.45, "duration": 0.33},
        {"word": "sabia?", "start": 0.5, "end": 0.75, "duration": 0.25},
    ]

    sidecar_path = out_wav.with_suffix(".words.json")
    assert sidecar_path.exists()
    envelope = json.loads(sidecar_path.read_text(encoding="utf-8"))
    assert envelope["schema_version"] == "1.0"
    assert envelope["audio_file"] == out_wav.name
    assert envelope["audio_duration_sec"] == 1.25
    assert envelope["audio_hash"] == compute_file_sha256(out_wav)
    assert envelope["text_hash"] == hashlib.sha256(text.encode("utf-8")).hexdigest()
    assert envelope["word_count"] == 2
    assert envelope["timestamps"] == synth.last_word_timestamps


def test_edge_tts_synthesizer_cleans_obsolete_sidecar_before_synthesis(tmp_path, monkeypatch):
    """Remove sidecar obsoleto e reseta last_word_timestamps antes de tentar nova síntese."""
    out_wav = tmp_path / "narration.wav"
    stale_sidecar = out_wav.with_suffix(".words.json")
    stale_sidecar.write_text(json.dumps({"timestamps": [{"word": "antigo", "start": 0.0, "end": 0.5}]}), encoding="utf-8")

    class FailingCommunicate:
        def __init__(self, text, voice, **kwargs):
            pass

        async def stream(self):
            raise RuntimeError("Falha de rede simulada no stream")
            yield  # pragma: no cover

    monkeypatch.setattr("edge_tts.Communicate", FailingCommunicate)

    synth = EdgeTTSVoiceSynthesizer(voice="pt-BR-AntonioNeural", rate="+0%")
    synth.last_word_timestamps = [{"word": "stale", "start": 0.0, "end": 0.2}]

    with pytest.raises(RuntimeError, match="Falha de rede simulada"):
        synth.synthesize("Novo roteiro", out_wav)

    assert not stale_sidecar.exists(), "Sidecar obsoleto deve ter sido removido antes da falha"
    assert synth.last_word_timestamps is None


def test_load_and_validate_word_timestamps_rejects_text_mismatch(tmp_path, caplog):
    """Rejeita sidecar quando text_hash diverge do roteiro esperado, acionando fallback proporcional."""
    caplog.set_level(logging.WARNING)
    audio_path = tmp_path / "audio.wav"
    audio_path.write_bytes(b"RIFFAUDIODATA")
    sidecar = audio_path.with_suffix(".words.json")
    envelope = {
        "schema_version": "1.0",
        "audio_file": audio_path.name,
        "audio_duration_sec": 1.0,
        "audio_hash": compute_file_sha256(audio_path),
        "text_hash": hashlib.sha256(b"Texto original").hexdigest(),
        "word_count": 2,
        "timestamps": [
            {"word": "Texto", "start": 0.0, "end": 0.4, "duration": 0.4},
            {"word": "original", "start": 0.4, "end": 1.0, "duration": 0.6},
        ],
    }
    sidecar.write_text(json.dumps(envelope), encoding="utf-8")

    result = load_and_validate_word_timestamps(
        sidecar,
        expected_text="Texto modificado",
        expected_duration=1.0,
        expected_audio_path=audio_path,
    )
    assert result is None
    assert "text_hash divergente" in caplog.text


def test_load_and_validate_word_timestamps_rejects_audio_mismatch(tmp_path, caplog):
    """Rejeita sidecar quando audio_hash diverge do arquivo de áudio real."""
    caplog.set_level(logging.WARNING)
    audio_a = tmp_path / "audio_a.wav"
    audio_b = tmp_path / "audio_b.wav"
    audio_a.write_bytes(b"RIFF_AUDIO_BYTES_A")
    audio_b.write_bytes(b"RIFF_AUDIO_BYTES_B")

    text = "Mesmo texto"
    sidecar = audio_b.with_suffix(".words.json")
    envelope = {
        "schema_version": "1.0",
        "audio_file": audio_a.name,
        "audio_duration_sec": 1.0,
        "audio_hash": compute_file_sha256(audio_a),
        "text_hash": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "word_count": 2,
        "timestamps": [
            {"word": "Mesmo", "start": 0.0, "end": 0.5, "duration": 0.5},
            {"word": "texto", "start": 0.5, "end": 1.0, "duration": 0.5},
        ],
    }
    sidecar.write_text(json.dumps(envelope), encoding="utf-8")

    result = load_and_validate_word_timestamps(
        sidecar,
        expected_text=text,
        expected_duration=1.0,
        expected_audio_path=audio_b,
    )
    assert result is None
    assert "audio_hash divergente" in caplog.text


def test_load_and_validate_word_timestamps_discards_corrupt_or_empty_sidecar(tmp_path, caplog):
    """Descarta sidecars ausentes, vazios, JSON quebrados, listas vazias ou com divergência > 0.15s."""
    caplog.set_level(logging.WARNING)

    # 1. Arquivo ausente
    assert load_and_validate_word_timestamps(tmp_path / "missing.words.json") is None

    # 2. Arquivo vazio
    empty_sidecar = tmp_path / "empty.words.json"
    empty_sidecar.write_text("   ", encoding="utf-8")
    assert load_and_validate_word_timestamps(empty_sidecar) is None

    # 3. JSON quebrado
    corrupt_sidecar = tmp_path / "corrupt.words.json"
    corrupt_sidecar.write_text("{broken json", encoding="utf-8")
    assert load_and_validate_word_timestamps(corrupt_sidecar) is None

    # 4. Lista vazia
    empty_list_sidecar = tmp_path / "empty_list.words.json"
    empty_list_sidecar.write_text(json.dumps({"timestamps": []}), encoding="utf-8")
    assert load_and_validate_word_timestamps(empty_list_sidecar) is None

    # 5. Divergência de duração > 0.15s
    dur_sidecar = tmp_path / "dur_mismatch.words.json"
    dur_sidecar.write_text(
        json.dumps({
            "audio_duration_sec": 2.0,
            "timestamps": [{"word": "Oi", "start": 0.0, "end": 0.5}],
        }),
        encoding="utf-8",
    )
    assert load_and_validate_word_timestamps(dur_sidecar, expected_duration=2.5) is None
    assert "Divergência temporal excessiva" in caplog.text


def test_fallback_voice_synthesizer_propagates_word_timestamps(tmp_path):
    """FallbackVoiceSynthesizer propaga last_word_timestamps do sintetizador bem-sucedido."""
    expected_ts = [{"word": "Foco", "start": 0.0, "end": 0.4, "duration": 0.4}]

    class FailingSynth(BaseVoiceSynthesizer):
        def synthesize(self, text, output_path, speaker_wav=None):
            raise RuntimeError("Primary down")

    class TimestampSynth(BaseVoiceSynthesizer):
        def __init__(self):
            self.last_word_timestamps = None

        def synthesize(self, text, output_path, speaker_wav=None):
            output_path.write_bytes(b"RIFFOK")
            self.last_word_timestamps = expected_ts
            return output_path, 0.5

    chain = FallbackVoiceSynthesizer(synthesizers=[FailingSynth(), TimestampSynth()])
    out, dur = chain.synthesize("Foco", tmp_path / "out.wav")
    assert out.exists()
    assert dur == 0.5
    assert chain.last_word_timestamps == expected_ts


def test_presynthesized_voice_loads_sidecar_and_delivers_word_timestamps(tmp_path):
    """PreSynthesizedVoice valida e copia o sidecar .words.json associado ao áudio mestre."""
    master_wav = tmp_path / "master.wav"
    MockVoiceSynthesizer(min_duration=1.5, max_duration=1.5).synthesize("Você sabe.", master_wav)
    master_sha = compute_file_sha256(master_wav)
    text = "Você sabe."
    timestamps = [
        {"word": "Você", "start": 0.1, "end": 0.6, "duration": 0.5},
        {"word": "sabe.", "start": 0.7, "end": 1.4, "duration": 0.7},
    ]
    master_sidecar = master_wav.with_suffix(".words.json")
    master_sidecar.write_text(
        json.dumps({
            "schema_version": "1.0",
            "audio_file": master_wav.name,
            "audio_duration_sec": 1.5,
            "audio_hash": master_sha,
            "text_hash": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "word_count": 2,
            "timestamps": timestamps,
        }),
        encoding="utf-8",
    )

    pre_voice = PreSynthesizedVoice(
        master_audio_path=master_wav,
        duration=1.5,
        sha256_hash=master_sha,
        expected_text=text,
    )
    target = tmp_path / "delivered" / "narration.wav"
    out, dur = pre_voice.synthesize(text, target)

    assert out == target.resolve()
    assert dur == 1.5
    assert pre_voice.last_word_timestamps == timestamps
    assert target.with_suffix(".words.json").exists()


def test_mock_and_xtts_synthesizers_gracefully_return_none_timestamps(tmp_path, monkeypatch):
    """MockVoiceSynthesizer e XTTSVoiceSynthesizer operam com last_word_timestamps=None sem falhas."""
    mock_wav = tmp_path / "mock.wav"
    stale_sidecar = mock_wav.with_suffix(".words.json")
    stale_sidecar.write_text("stale", encoding="utf-8")

    mock_synth = MockVoiceSynthesizer(min_duration=1.5, max_duration=1.5)
    _, mock_dur = mock_synth.synthesize("Fallback proporcional.", mock_wav)
    assert mock_dur > 0
    assert mock_synth.last_word_timestamps is None
    assert not stale_sidecar.exists()

    xtts = XTTSVoiceSynthesizer()

    class FakeTTS:
        def tts_to_file(self, **kwargs):
            Path(kwargs["file_path"]).write_bytes(b"RIFFXTTS")

    monkeypatch.setattr(xtts, "_load", lambda: FakeTTS())
    monkeypatch.setattr("viralpanel.studio.voice.probe_duration", lambda p: 2.0)

    xtts_wav = tmp_path / "xtts.wav"
    _, xtts_dur = xtts.synthesize("Teste XTTS", xtts_wav)
    assert xtts_dur == 2.0
    assert xtts.last_word_timestamps is None


def test_fallback_voice_synthesizer_blocks_mock_when_mock_mode_false(tmp_path, monkeypatch):
    """Com PIPELINE_MOCK_MODE=false, FallbackVoiceSynthesizer não inclui MockVoiceSynthesizer e propaga RuntimeError."""
    from viralpanel.config import Settings

    monkeypatch.setattr(
        "viralpanel.studio.voice.get_settings",
        lambda: Settings(pipeline_mock_mode=False, tts_provider="edge", _env_file=None),
    )

    class FailingCommunicate:
        def __init__(self, text, voice, **kwargs):
            pass

        async def stream(self):
            raise RuntimeError("Edge-TTS unreachable in production")
            yield  # pragma: no cover

    monkeypatch.setattr("edge_tts.Communicate", FailingCommunicate)

    def _failing_direct(*args, **kwargs):
        raise RuntimeError("Edge-TTS direto unreachable in production")

    monkeypatch.setattr("viralpanel.studio.edge_ws.synthesize_edge_tts", _failing_direct)

    chain = FallbackVoiceSynthesizer()
    assert not any(isinstance(s, MockVoiceSynthesizer) for s in chain.synthesizers)

    with pytest.raises(RuntimeError, match="Todos os sintetizadores de voz falharam"):
        chain.synthesize("Roteiro real sem fallback de mock", tmp_path / "fail_closed.wav")


def test_fallback_voice_synthesizer_includes_mock_when_mock_mode_true(tmp_path, monkeypatch):
    """Com PIPELINE_MOCK_MODE=true, FallbackVoiceSynthesizer mantém MockVoiceSynthesizer na cadeia padrão."""
    from viralpanel.config import Settings

    monkeypatch.setattr(
        "viralpanel.studio.voice.get_settings",
        lambda: Settings(pipeline_mock_mode=True, tts_provider="edge", _env_file=None),
    )

    chain = FallbackVoiceSynthesizer()
    assert any(isinstance(s, MockVoiceSynthesizer) for s in chain.synthesizers)






def _make_pause_wav(path: Path, segments: list[tuple[str, float]]) -> None:
    """Monta um WAV sintético a partir de trechos ('sine'|'silence', segundos)."""
    inputs: list[str] = []
    for kind, duration in segments:
        if kind == "sine":
            inputs += ["-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={duration}"]
        else:
            inputs += ["-f", "lavfi", "-i", f"anullsrc=r=44100:cl=mono:d={duration}"]
    n = len(segments)
    concat = "".join(f"[{i}:a]" for i in range(n)) + f"concat=n={n}:v=0:a=1"
    subprocess.run(
        ["ffmpeg", "-y", *inputs, "-filter_complex", concat, str(path)],
        check=True, capture_output=True,
    )


def test_detect_silences_finds_internal_pauses(tmp_path):
    """Detecta as pausas internas de um WAV sintético com os intervalos certos."""
    if shutil.which("ffmpeg") is None:
        pytest.skip("FFmpeg não disponível")
    wav_path = tmp_path / "pauses.wav"
    _make_pause_wav(wav_path, [("sine", 1.0), ("silence", 0.9), ("sine", 1.0), ("silence", 0.9), ("sine", 1.0)])
    assert probe_duration(wav_path) == pytest.approx(4.8, abs=0.05)
    silences = detect_silences(wav_path)
    assert len(silences) == 2
    assert silences[0][0] == pytest.approx(1.0, abs=0.08)
    assert silences[0][1] == pytest.approx(1.9, abs=0.08)
    assert silences[1][0] == pytest.approx(2.9, abs=0.08)
    assert silences[1][1] == pytest.approx(3.8, abs=0.08)


def test_adjust_word_timestamps_for_pause_compression():
    """Desloca timestamps: palavras após cada pausa longa perdem o excedente cortado."""
    words = [
        {"word": "um", "start": 0.2, "end": 0.8, "duration": 0.6},
        {"word": "dois", "start": 2.1, "end": 2.7, "duration": 0.6},
        {"word": "três", "start": 4.0, "end": 4.6, "duration": 0.6},
    ]
    adjusted = adjust_word_timestamps_for_pause_compression(words, [(1.0, 1.9), (2.9, 3.8)])
    assert adjusted[0]["start"] == pytest.approx(0.2, abs=0.01)
    assert adjusted[0]["end"] == pytest.approx(0.8, abs=0.01)
    assert adjusted[1]["start"] == pytest.approx(1.5, abs=0.01)
    assert adjusted[1]["end"] == pytest.approx(2.1, abs=0.01)
    assert adjusted[2]["start"] == pytest.approx(2.8, abs=0.01)
    assert adjusted[2]["end"] == pytest.approx(3.4, abs=0.01)
    # Palavras continuam ordenadas e sem sobreposição.
    assert adjusted[0]["end"] <= adjusted[1]["start"] <= adjusted[1]["end"] <= adjusted[2]["start"]


def test_compress_long_pauses_caps_internal_silences_and_shifts_timestamps(tmp_path):
    """Regra Coragem: duas pausas de 0,9s viram 0,3s; duração 4,8s -> ~3,6s e
    os timestamps das palavras após cada pausa deslocam junto."""
    if shutil.which("ffmpeg") is None:
        pytest.skip("FFmpeg não disponível")
    wav_path = tmp_path / "long_pauses.wav"
    _make_pause_wav(wav_path, [("sine", 1.0), ("silence", 0.9), ("sine", 1.0), ("silence", 0.9), ("sine", 1.0)])
    words = [
        {"word": "um", "start": 0.2, "end": 0.8, "duration": 0.6},
        {"word": "dois", "start": 2.1, "end": 2.7, "duration": 0.6},
        {"word": "três", "start": 4.0, "end": 4.6, "duration": 0.6},
    ]
    new_duration, adjusted = compress_long_pauses(wav_path, words)
    assert new_duration == pytest.approx(3.6, abs=0.1)
    assert adjusted is not None
    assert adjusted[0]["start"] == pytest.approx(0.2, abs=0.08)
    assert adjusted[1]["start"] == pytest.approx(1.5, abs=0.08)
    assert adjusted[1]["end"] == pytest.approx(2.1, abs=0.08)
    assert adjusted[2]["start"] == pytest.approx(2.8, abs=0.08)
    assert adjusted[2]["end"] == pytest.approx(3.4, abs=0.08)
    # O áudio comprimido de fato tem as pausas curtas.
    assert detect_silences(wav_path) == [] or all(
        (e - s) <= 0.35 for (s, e) in detect_silences(wav_path)
    )


def test_compress_long_pauses_keeps_short_silences(tmp_path):
    """Pausas de até 0,3s (respiração natural) não são tocadas."""
    if shutil.which("ffmpeg") is None:
        pytest.skip("FFmpeg não disponível")
    wav_path = tmp_path / "short_pauses.wav"
    _make_pause_wav(wav_path, [("sine", 1.0), ("silence", 0.2), ("sine", 1.0)])
    words = [
        {"word": "um", "start": 0.2, "end": 0.8, "duration": 0.6},
        {"word": "dois", "start": 1.4, "end": 1.9, "duration": 0.5},
    ]
    before = probe_duration(wav_path)
    new_duration, adjusted = compress_long_pauses(wav_path, words)
    assert new_duration == pytest.approx(before, abs=0.05)
    assert adjusted == words
    """Regra 2: WAV com 1s de seno + 1.5s de silêncio final é aparado para ~1.0-1.2s;
    o início do áudio não é tocado (primeiros 0.5s idênticos antes/depois)."""
    if shutil.which("ffmpeg") is None:
        pytest.skip("FFmpeg não disponível")
    wav_path = tmp_path / "trailing.wav"
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi",
            "-i", "sine=frequency=440:sample_rate=44100:duration=1.0",
            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono:d=1.5",
            "-filter_complex", "[0:a][1:a]concat=n=2:v=0:a=1",
            str(wav_path),
        ],
        check=True, capture_output=True,
    )
    assert probe_duration(wav_path) == pytest.approx(2.5, abs=0.05)

    def _head_bytes(path: Path) -> bytes:
        out = tmp_path / f"head_{path.stem}.raw"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(path), "-t", "0.5",
             "-f", "s16le", "-ac", "1", "-ar", "44100", str(out)],
            check=True, capture_output=True,
        )
        return out.read_bytes()

    head_before = _head_bytes(wav_path)
    new_duration = trim_trailing_silence(wav_path)
    assert 1.0 <= new_duration <= 1.2, f"Duração após aparo: {new_duration}"
    assert _head_bytes(wav_path) == head_before


def test_trim_trailing_silence_keeps_audio_without_trailing_silence(tmp_path):
    """Regra 2: WAV sem silêncio final não é encurtado pelo aparo."""
    if shutil.which("ffmpeg") is None:
        pytest.skip("FFmpeg não disponível")
    wav_path = tmp_path / "no_trailing.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi",
         "-i", "sine=frequency=440:sample_rate=44100:duration=1.0",
         "-c:a", "pcm_s16le", str(wav_path)],
        check=True, capture_output=True,
    )
    assert trim_trailing_silence(wav_path) == pytest.approx(1.0, abs=0.05)


def test_trim_trailing_silence_on_real_moon_narration(tmp_path):
    """Regra 2 (real): narração da Lua (Edge-TTS, 21.744s) aparada — sempre numa
    CÓPIA, nunca no original. O silêncio final (~0.77s) é cortado; o silêncio
    interno do meio da narração (~18.7s) é preservado."""
    if shutil.which("ffmpeg") is None:
        pytest.skip("FFmpeg não disponível")
    src = Path.home() / "workspace" / "tmp-zunto-lua-run" / "narration.wav"
    if not src.exists():
        pytest.skip("Narração real da Lua não disponível neste ambiente")
    wav_path = tmp_path / "lua_narration.wav"
    shutil.copy2(src, wav_path)
    before = probe_duration(wav_path)
    assert before == pytest.approx(21.744, abs=0.05)
    after = trim_trailing_silence(wav_path)
    assert 20.9 <= after <= 21.2, f"Duração após aparo: {after} (antes: {before})"
    assert before - after >= 0.5
    assert src.stat().st_size == 1043790, "Original da Lua não pode ser alterado"


def test_trailing_silence_trim_filter_format():
    """Regra 2: o filtro usa areverse + silenceremove no início do reverso."""
    assert trailing_silence_trim_filter() == (
        "areverse,silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.1,areverse"
    )
