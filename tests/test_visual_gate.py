from __future__ import annotations

import builtins
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from viralpanel.media.visual_gate import (
    OcrDetection,
    RapidOCREngine,
    SourceVisualQualityGate,
    VisualGateTechnicalError,
    VisualQualityConfig,
    cleanup_media_files,
)


class _StubOcrEngine:
    def __init__(self, per_frame: list[list[OcrDetection]]) -> None:
        self._per_frame = per_frame
        self._idx = 0

    def detect(self, image_path: Path) -> list[OcrDetection]:
        if self._idx < len(self._per_frame):
            res = self._per_frame[self._idx]
        else:
            res = []
        self._idx += 1
        return res


def _fake_extract_factory():
    def _fake_extract(self, video_path: Path, timestamp: float, output_path: Path) -> None:
        output_path.write_bytes(b"fake-jpg")

    return _fake_extract


def test_compute_sample_timestamps_short_and_long_videos() -> None:
    gate = SourceVisualQualityGate(config=VisualQualityConfig(max_samples=12))

    short_ts = gate.compute_sample_timestamps(8.0)
    assert len(short_ts) == 12
    assert short_ts[0] == pytest.approx(0.4, abs=1e-3)
    assert short_ts[-1] == pytest.approx(7.6, abs=1e-3)
    assert all(short_ts[i] < short_ts[i + 1] for i in range(len(short_ts) - 1))

    long_ts = gate.compute_sample_timestamps(120.0)
    assert len(long_ts) == 12
    assert long_ts[0] == pytest.approx(6.0, abs=1e-3)
    assert long_ts[-1] == pytest.approx(114.0, abs=1e-3)
    assert all(long_ts[i] < long_ts[i + 1] for i in range(len(long_ts) - 1))


def test_rapidocr_unavailable_fails_closed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    real_import = builtins.__import__

    def _blocked_import(name, *args, **kwargs):
        if name == "rapidocr_onnxruntime":
            raise ImportError("No module named 'rapidocr_onnxruntime'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _blocked_import)

    video = tmp_path / "source.mp4"
    video.write_bytes(b"video")

    gate = SourceVisualQualityGate(ocr_engine=RapidOCREngine())
    with (
        patch.object(SourceVisualQualityGate, "_probe_duration", return_value=20.0),
        patch.object(SourceVisualQualityGate, "_extract_frame", _fake_extract_factory()),
    ):
        result = gate.evaluate(video)

    assert result.approved is False
    assert result.reason == "ocr_unavailable"
    assert result.error is not None
    assert "ocr_unavailable" in result.error


def test_ffmpeg_error_fails_closed(tmp_path: Path) -> None:
    video = tmp_path / "source.mp4"
    video.write_bytes(b"video")

    gate = SourceVisualQualityGate(ocr_engine=_StubOcrEngine([]))
    with patch.object(
        SourceVisualQualityGate,
        "_probe_duration",
        side_effect=VisualGateTechnicalError("ffmpeg_error: corrupt container"),
    ):
        result = gate.evaluate(video)

    assert result.approved is False
    assert result.reason == "ffmpeg_error"
    assert result.error is not None


def test_ffprobe_and_ffmpeg_timeouts_fail_closed(tmp_path: Path) -> None:
    video = tmp_path / "source.mp4"
    video.write_bytes(b"video")

    gate = SourceVisualQualityGate(
        config=VisualQualityConfig(ffprobe_timeout_seconds=1, ffmpeg_timeout_seconds=1),
        ocr_engine=_StubOcrEngine([]),
    )

    with patch("viralpanel.media.visual_gate.subprocess.run", side_effect=subprocess.TimeoutExpired("ffprobe", 1)):
        res_probe = gate.evaluate(video)
    assert res_probe.approved is False
    assert res_probe.reason == "ffprobe_timeout"
    assert res_probe.error is not None

    with (
        patch.object(SourceVisualQualityGate, "_probe_duration", return_value=15.0),
        patch("viralpanel.media.visual_gate.subprocess.run", side_effect=subprocess.TimeoutExpired("ffmpeg", 1)),
    ):
        res_ff = gate.evaluate(video)
    assert res_ff.approved is False
    assert res_ff.reason == "ffmpeg_timeout"
    assert res_ff.error is not None


def test_cleanup_media_files_partial_failure_is_idempotent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    f1 = tmp_path / "source.mp4"
    f2 = tmp_path / "audio.wav"
    missing = tmp_path / "missing.wav"
    f1.write_bytes(b"v")
    f2.write_bytes(b"a")

    real_unlink = Path.unlink

    def _flaky_unlink(self: Path, missing_ok: bool = False) -> None:
        if self == f1:
            raise OSError("Permission denied")
        real_unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", _flaky_unlink)

    report = cleanup_media_files([f1, f2, missing])
    assert str(f2) in report["removed"]
    assert str(f1) in report["errors"]
    assert not f2.exists()
    assert f1.exists()


def test_incidental_scene_text_is_approved(tmp_path: Path) -> None:
    video = tmp_path / "source.mp4"
    video.write_bytes(b"video")

    # Only 2 of 12 frames have incidental text -> well below hard_subs (0.35) and watermark (0.65)
    per_frame = [
        [OcrDetection(text="CAFÉ", confidence=0.9, y_center_norm=0.20)],
        [],
        [OcrDetection(text="EXIT", confidence=0.85, y_center_norm=0.50)],
    ] + [[] for _ in range(9)]

    gate = SourceVisualQualityGate(ocr_engine=_StubOcrEngine(per_frame))
    with (
        patch.object(SourceVisualQualityGate, "_probe_duration", return_value=30.0),
        patch.object(SourceVisualQualityGate, "_extract_frame", _fake_extract_factory()),
    ):
        result = gate.evaluate(video)

    assert result.approved is True
    assert result.reason is None
    assert result.error is None


def test_persistent_hard_subs_rejected(tmp_path: Path) -> None:
    video = tmp_path / "source.mp4"
    video.write_bytes(b"video")

    # 6 of 12 frames (50% >= 35%) have text in subtitle region (0.35..0.88)
    per_frame = [
        [OcrDetection(text="Você precisa ver isso", confidence=0.92, y_center_norm=0.72)]
        if i % 2 == 0
        else []
        for i in range(12)
    ]

    gate = SourceVisualQualityGate(ocr_engine=_StubOcrEngine(per_frame))
    with (
        patch.object(SourceVisualQualityGate, "_probe_duration", return_value=24.0),
        patch.object(SourceVisualQualityGate, "_extract_frame", _fake_extract_factory()),
    ):
        result = gate.evaluate(video)

    assert result.approved is False
    assert result.reason == "hard_subs"
    assert result.error is None


def test_top_positioned_hard_subs_rejected(tmp_path: Path) -> None:
    video = tmp_path / "source.mp4"
    video.write_bytes(b"video")

    # 11 of 12 frames (91.7% >= 35%) have hardcoded subtitles at top (y=0.13)
    per_frame = [
        [OcrDetection(text="pertinho da borda", confidence=0.88, y_center_norm=0.13)]
        if i != 5
        else []
        for i in range(12)
    ]

    gate = SourceVisualQualityGate(ocr_engine=_StubOcrEngine(per_frame))
    with (
        patch.object(SourceVisualQualityGate, "_probe_duration", return_value=168.6),
        patch.object(SourceVisualQualityGate, "_extract_frame", _fake_extract_factory()),
    ):
        result = gate.evaluate(video)

    assert result.approved is False
    assert result.reason == "hard_subs"
    assert result.metrics["subtitle_frames"] == 11
    assert result.error is None


def test_persistent_watermark_rejected(tmp_path: Path) -> None:
    video = tmp_path / "source.mp4"
    video.write_bytes(b"video")

    # 9 of 12 frames (75% >= 65%) have @creator_handle watermark
    per_frame = [
        [OcrDetection(text="@creator_handle", confidence=0.95, y_center_norm=0.12)]
        if i < 9
        else []
        for i in range(12)
    ]

    gate = SourceVisualQualityGate(ocr_engine=_StubOcrEngine(per_frame))
    with (
        patch.object(SourceVisualQualityGate, "_probe_duration", return_value=24.0),
        patch.object(SourceVisualQualityGate, "_extract_frame", _fake_extract_factory()),
    ):
        result = gate.evaluate(video)

    assert result.approved is False
    assert result.reason == "watermark"
    assert result.error is None
    assert "@creator_handle" in result.metrics["watermark_samples"]
