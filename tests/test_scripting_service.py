"""Testes do ScriptingService: portão visual (fonte limpa) e registro de rejeição."""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from viralpanel.database import Base
from viralpanel.media.transcriber import MockTranscriber
from viralpanel.media.visual_gate import (
    SourceVisualQualityError,
    VisualGateTechnicalError,
    VisualQualityResult,
)
from viralpanel.models import SourceVideo
from viralpanel.scripting.gemini import MockGeminiScriptWriter
from viralpanel.scripting.service import ScriptingService


class _StubDownloader:
    def __init__(self, tmp_path):
        self.tmp_path = tmp_path

    def fetch(self, run_id, url):
        v = self.tmp_path / "source.mp4"
        a = self.tmp_path / "audio.wav"
        v.write_bytes(b"video")
        a.write_bytes(b"audio")
        return v, a


class _StubGate:
    def __init__(self, result):
        self.result = result

    def evaluate(self, video_path):
        return self.result


def _setup_db():
    eng = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(eng)
    factory = sessionmaker(bind=eng, expire_on_commit=False)
    with factory() as db:
        src = SourceVideo(
            url="https://www.tiktok.com/@creator/video/1",
            author="creator",
            score=90.0,
            status="pending",
            reservation_token="tok-1",
            metrics={"title": "Teste"},
        )
        db.add(src)
        db.commit()
        return factory, src.id


def test_gate_rejection_records_watermark_reason_and_cleans_media(tmp_path):
    factory, src_id = _setup_db()
    gate = _StubGate(
        VisualQualityResult(
            approved=False,
            reason="watermark",
            checked_at="2026-12-11T00:00:00+00:00",
            metrics={"watermark_ratio": 0.9},
            error=None,
        )
    )
    service = ScriptingService(
        _StubDownloader(tmp_path), MockTranscriber(), MockGeminiScriptWriter(), visual_gate=gate
    )
    with factory() as db:
        src = db.get(SourceVideo, src_id)
        with pytest.raises(SourceVisualQualityError, match="watermark"):
            service.process(db=db, run_id="run-gate-wm", source=src)
    assert not (tmp_path / "source.mp4").exists()
    assert not (tmp_path / "audio.wav").exists()
    with factory() as db:
        src = db.get(SourceVideo, src_id)
        assert src.status == "skipped_watermark"
        assert src.metrics["visual_quality_gate"]["reason"] == "watermark"
        assert src.metrics["visual_quality_gate"]["metrics"]["watermark_ratio"] == 0.9


def test_gate_technical_error_records_reason_and_stays_fail_closed(tmp_path):
    """Erro técnico do portão (ex.: OCR indisponível): registra o motivo no
    candidato e sobe o erro sem liberar o lease — fail-closed com auditoria."""
    factory, src_id = _setup_db()
    gate = _StubGate(
        VisualQualityResult(
            approved=False,
            reason="ocr_unavailable",
            checked_at="2026-12-11T00:00:00+00:00",
            metrics={},
            error="ocr_unavailable: RapidOCR não carregou",
        )
    )
    service = ScriptingService(
        _StubDownloader(tmp_path), MockTranscriber(), MockGeminiScriptWriter(), visual_gate=gate
    )
    with factory() as db:
        src = db.get(SourceVideo, src_id)
        with pytest.raises(VisualGateTechnicalError, match="ocr_unavailable"):
            service.process(db=db, run_id="run-gate-err", source=src)
    with factory() as db:
        src = db.get(SourceVideo, src_id)
        # Status/lease mantidos: o candidato pode ser retomado após expirar o lease.
        assert src.status == "analyzing"
        assert src.reservation_token == "tok-1"
        gate_info = src.metrics["visual_quality_gate"]
        assert gate_info["reason"] == "ocr_unavailable"
        assert "RapidOCR" in gate_info["error"]
