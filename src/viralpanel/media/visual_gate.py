from __future__ import annotations

import logging
import re
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Iterable, Protocol

logger = logging.getLogger(__name__)


class SourceVisualQualityError(RuntimeError):
    """Raised when a source video fails visual quality screening (hard_subs or watermark)."""


class VisualGateTechnicalError(RuntimeError):
    """Raised when the visual quality gate encounters a technical failure (fail-closed)."""


@dataclass(frozen=True)
class VisualQualityConfig:
    max_samples: int = 12
    min_confidence: float = 0.6
    subtitle_region_y_min: float = 0.35
    subtitle_region_y_max: float = 0.88
    subtitle_min_frame_ratio: float = 0.35
    watermark_min_frame_ratio: float = 0.65
    watermark_regex: str = r"@\w+|tiktok"
    ffprobe_timeout_seconds: int = 15
    ffmpeg_timeout_seconds: int = 20


@dataclass(frozen=True)
class VisualQualityResult:
    approved: bool
    reason: str | None
    checked_at: str
    metrics: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


@dataclass(frozen=True)
class OcrDetection:
    text: str
    confidence: float
    y_center_norm: float


class OcrEngine(Protocol):
    def detect(self, image_path: Path) -> list[OcrDetection]:
        """Run OCR on an image and return normalized detections."""


class RapidOCREngine:
    """Lazy-loaded RapidOCR engine with fail-closed behavior."""

    def __init__(self) -> None:
        self._ocr: Any | None = None

    def _ensure_loaded(self) -> Any:
        if self._ocr is not None:
            return self._ocr
        try:
            from rapidocr_onnxruntime import RapidOCR  # type: ignore[import-untyped]
        except Exception as exc:  # pragma: no cover - covered via mock
            raise VisualGateTechnicalError(f"ocr_unavailable: {exc}") from exc

        try:
            self._ocr = RapidOCR()
        except Exception as exc:
            raise VisualGateTechnicalError(f"ocr_unavailable: {exc}") from exc
        return self._ocr

    def detect(self, image_path: Path) -> list[OcrDetection]:
        ocr = self._ensure_loaded()
        try:
            from PIL import Image

            with Image.open(image_path) as img:
                _, height = img.size
            raw_result, _ = ocr(str(image_path))
        except VisualGateTechnicalError:
            raise
        except Exception as exc:
            raise VisualGateTechnicalError(f"ocr_error: {exc}") from exc

        if not raw_result or height <= 0:
            return []

        detections: list[OcrDetection] = []
        for item in raw_result:
            if not isinstance(item, (list, tuple)) or len(item) < 3:
                continue
            box, text, conf = item[0], str(item[1]).strip(), float(item[2])
            if not text or not box:
                continue
            y_coords = [float(pt[1]) for pt in box if isinstance(pt, (list, tuple)) and len(pt) >= 2]
            if not y_coords:
                continue
            y_center_norm = (sum(y_coords) / len(y_coords)) / float(height)
            detections.append(
                OcrDetection(
                    text=text,
                    confidence=conf,
                    y_center_norm=max(0.0, min(1.0, y_center_norm)),
                )
            )
        return detections


def cleanup_media_files(paths: Iterable[Path]) -> dict[str, Any]:
    """Idempotently remove temporary pipeline media files (source.mp4, audio.wav)."""
    removed: list[str] = []
    errors: dict[str, str] = {}
    for path in paths:
        try:
            if path.exists():
                path.unlink()
                removed.append(str(path))
        except OSError as exc:
            errors[str(path)] = str(exc)
            logger.warning("Failed to remove temporary media file %s: %s", path, exc)
    return {"removed": removed, "errors": errors}


class SourceVisualQualityGate:
    """Visual quality gate for source videos before Whisper/Studio processing.

    v1 limitation:
        OCR detects persistent textual watermarks (e.g., ``@username``, ``tiktok``)
        and embedded subtitles (hard-subs), not pure graphic logos without text.
        ``approved=True`` indicates only technical visual cleanliness, not legal
        authorization to reuse third-party source material.
    """

    def __init__(
        self,
        config: VisualQualityConfig | None = None,
        ocr_engine: OcrEngine | None = None,
    ) -> None:
        self.config = config or VisualQualityConfig()
        self.ocr_engine: OcrEngine = ocr_engine or RapidOCREngine()
        self._watermark_pattern = re.compile(self.config.watermark_regex, re.IGNORECASE)

    @staticmethod
    def _now_iso() -> str:
        return datetime.now(timezone.utc).isoformat()

    def _probe_duration(self, video_path: Path) -> float:
        cmd = [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(video_path),
        ]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=self.config.ffprobe_timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise VisualGateTechnicalError(
                f"ffprobe_timeout: exceeded {self.config.ffprobe_timeout_seconds}s"
            ) from exc
        except OSError as exc:
            raise VisualGateTechnicalError(f"ffmpeg_error: ffprobe failed ({exc})") from exc

        if proc.returncode != 0:
            stderr = (proc.stderr or "").strip()
            raise VisualGateTechnicalError(f"ffmpeg_error: ffprobe exit {proc.returncode}: {stderr}")

        try:
            duration = float((proc.stdout or "").strip())
        except ValueError as exc:
            raise VisualGateTechnicalError(f"ffmpeg_error: invalid ffprobe duration '{proc.stdout}'") from exc

        if duration <= 0:
            raise VisualGateTechnicalError(f"ffmpeg_error: non-positive duration {duration}")
        return duration

    def compute_sample_timestamps(self, duration: float) -> list[float]:
        """Compute up to ``max_samples`` timestamps uniformly distributed in [5%, 95%] of duration."""
        n = max(1, self.config.max_samples)
        start = duration * 0.05
        end = duration * 0.95
        if n == 1 or end <= start:
            return [round(duration * 0.5, 3)]
        step = (end - start) / (n - 1)
        return [round(start + i * step, 3) for i in range(n)]

    def _extract_frame(self, video_path: Path, timestamp: float, output_path: Path) -> None:
        cmd = [
            "ffmpeg",
            "-y",
            "-ss",
            f"{timestamp:.3f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            "-q:v",
            "2",
            str(output_path),
        ]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=self.config.ffmpeg_timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise VisualGateTechnicalError(
                f"ffmpeg_timeout: exceeded {self.config.ffmpeg_timeout_seconds}s at {timestamp:.3f}s"
            ) from exc
        except OSError as exc:
            raise VisualGateTechnicalError(f"ffmpeg_error: ffmpeg failed ({exc})") from exc

        if proc.returncode != 0 or not output_path.exists():
            stderr = (proc.stderr or "").strip()
            raise VisualGateTechnicalError(f"ffmpeg_error: ffmpeg exit {proc.returncode}: {stderr}")

    def evaluate(self, video_path: Path) -> VisualQualityResult:
        checked_at = self._now_iso()
        if not video_path.exists():
            return VisualQualityResult(
                approved=False,
                reason="ffmpeg_error",
                checked_at=checked_at,
                metrics={},
                error=f"ffmpeg_error: video_path not found: {video_path}",
            )

        try:
            duration = self._probe_duration(video_path)
            timestamps = self.compute_sample_timestamps(duration)
        except VisualGateTechnicalError as exc:
            msg = str(exc)
            reason = msg.split(":", 1)[0] if ":" in msg else "ffmpeg_error"
            return VisualQualityResult(
                approved=False,
                reason=reason,
                checked_at=checked_at,
                metrics={},
                error=msg,
            )

        subtitle_frames = 0
        watermark_frames = 0
        watermark_samples: list[str] = []

        with TemporaryDirectory(prefix="vp_visual_gate_") as tmpdir:
            tmp_root = Path(tmpdir)
            for idx, ts in enumerate(timestamps):
                frame_path = tmp_root / f"frame_{idx:02d}.jpg"
                try:
                    self._extract_frame(video_path, ts, frame_path)
                    detections = self.ocr_engine.detect(frame_path)
                except VisualGateTechnicalError as exc:
                    msg = str(exc)
                    reason = msg.split(":", 1)[0] if ":" in msg else "ocr_error"
                    return VisualQualityResult(
                        approved=False,
                        reason=reason,
                        checked_at=checked_at,
                        metrics={"duration": duration, "sampled_frames": idx},
                        error=msg,
                    )

                frame_has_sub = False
                frame_has_wm = False
                for det in detections:
                    if det.confidence < self.config.min_confidence:
                        continue
                    if self._watermark_pattern.search(det.text):
                        frame_has_wm = True
                        if det.text not in watermark_samples:
                            watermark_samples.append(det.text)
                    elif (
                        self.config.subtitle_region_y_min
                        <= det.y_center_norm
                        <= self.config.subtitle_region_y_max
                    ):
                        frame_has_sub = True

                if frame_has_wm:
                    watermark_frames += 1
                if frame_has_sub:
                    subtitle_frames += 1

        total = len(timestamps)
        watermark_ratio = watermark_frames / total
        subtitle_ratio = subtitle_frames / total
        metrics: dict[str, Any] = {
            "duration": duration,
            "sampled_frames": total,
            "watermark_frames": watermark_frames,
            "watermark_ratio": round(watermark_ratio, 4),
            "subtitle_frames": subtitle_frames,
            "subtitle_ratio": round(subtitle_ratio, 4),
            "watermark_samples": watermark_samples[:5],
        }

        if watermark_ratio >= self.config.watermark_min_frame_ratio:
            return VisualQualityResult(
                approved=False,
                reason="watermark",
                checked_at=checked_at,
                metrics=metrics,
                error=None,
            )

        if subtitle_ratio >= self.config.subtitle_min_frame_ratio:
            return VisualQualityResult(
                approved=False,
                reason="hard_subs",
                checked_at=checked_at,
                metrics=metrics,
                error=None,
            )

        return VisualQualityResult(
            approved=True,
            reason=None,
            checked_at=checked_at,
            metrics=metrics,
            error=None,
        )
