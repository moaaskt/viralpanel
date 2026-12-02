import pytest

fakeredis = pytest.importorskip("fakeredis")

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from viralpanel.celery_app import celery_app
from viralpanel.database import Base
from viralpanel.idempotency import IdempotencyManager
from viralpanel.models import Asset, PipelineRun, SourceVideo
from viralpanel.scripting.service import InsufficientSpeechError
from viralpanel.storage import StorageManager
from viralpanel.tasks import _run_pipeline, build_default_services, trigger_daily_pipeline


def test_beat_schedule_and_timezone():
    entry = celery_app.conf.beat_schedule["daily-pipeline-trigger"]
    assert celery_app.conf.timezone == "America/Sao_Paulo"
    assert entry["schedule"].hour == {1} and entry["schedule"].minute == {0}
    assert celery_app.conf.task_acks_late is True


def test_task_records_run_and_is_idempotent(tmp_path):
    eng = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(eng)
    factory = sessionmaker(bind=eng, expire_on_commit=False)
    locker = IdempotencyManager(client=fakeredis.FakeRedis())

    discovery, scripting, studio, supervision, publishing = build_default_services(mock=True)
    storage = StorageManager(tmp_path)
    scripting.downloader.storage = storage
    studio.storage = storage
    kw = {
        "session_factory": factory,
        "locker": locker,
        "discovery_service": discovery,
        "scripting_service": scripting,
        "studio_service": studio,
        "supervision_service": supervision,
        "publishing_service": publishing,
    }

    r1 = trigger_daily_pipeline.apply(args=["2026-01-01"], kwargs=kw).get()
    r2 = trigger_daily_pipeline.apply(args=["2026-01-01"], kwargs=kw).get()

    assert r1["status"] == "success"
    assert r1["selected_video_id"] and r1["script_id"] and r1["final_asset_id"]
    assert r1["approval_status"] in ("awaiting_approval", "approved")
    assert r2["status"] == "skipped"
    with factory() as s:
        assert len(s.scalars(select(PipelineRun)).all()) == 1


def test_task_falls_back_to_next_candidate_on_insufficient_speech(tmp_path):
    eng = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(eng)
    factory = sessionmaker(bind=eng, expire_on_commit=False)
    locker = IdempotencyManager(client=fakeredis.FakeRedis())

    discovery, scripting, studio, supervision, publishing = build_default_services(mock=True)
    storage = StorageManager(tmp_path)
    scripting.downloader.storage = storage
    studio.storage = storage

    original_process = scripting.process
    calls = {"count": 0}

    def flaky_process(db, run_id, source):
        calls["count"] += 1
        if calls["count"] == 1:
            source.status = "skipped_no_speech"
            db.commit()
            raise InsufficientSpeechError(f"Vídeo {source.url} sem fala")
        return original_process(db, run_id, source)

    scripting.process = flaky_process

    kw = {
        "session_factory": factory,
        "locker": locker,
        "discovery_service": discovery,
        "scripting_service": scripting,
        "studio_service": studio,
        "supervision_service": supervision,
        "publishing_service": publishing,
    }

    res = trigger_daily_pipeline.apply(args=["2026-01-02"], kwargs=kw).get()
    assert res["status"] == "success"
    assert calls["count"] == 2
    with factory() as s:
        skipped = s.scalars(select(SourceVideo).where(SourceVideo.status == "skipped_no_speech")).all()
        assert len(skipped) == 1


def test_run_pipeline_success(tmp_path):
    eng = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(eng)
    factory = sessionmaker(bind=eng, expire_on_commit=False)

    discovery, scripting, studio, supervision, publishing = build_default_services(mock=True)
    storage = StorageManager(tmp_path)
    scripting.downloader.storage = storage
    studio.storage = storage

    with factory() as db:
        run = PipelineRun(status="running", stage="started", run_metadata={"run_date": "2026-01-03"})
        db.add(run)
        db.commit()

        summary = _run_pipeline(
            run=run,
            db=db,
            discovery_service=discovery,
            scripting_service=scripting,
            studio_service=studio,
            supervision_service=supervision,
            publishing_service=publishing,
        )

        assert summary["selected_video_id"] is not None
        assert summary["script_id"] is not None
        assert summary["final_asset_id"] is not None
        assert summary["final_video_path"] is not None
        assert summary["final_video_duration"] is not None

        # Verificar persistência dos assets no banco: 2 de scripting + 3 do studio
        assets = db.scalars(select(Asset).where(Asset.script_id == summary["script_id"])).all()
        assert len(assets) == 5
        types = {a.asset_type for a in assets}
        assert {"source_video", "source_audio", "audio", "avatar", "final_video"} == types

        # Verificar status do source video: transiciona por produced e chega em awaiting_approval/approved
        src_video = db.get(SourceVideo, summary["selected_video_id"])
        assert src_video is not None
        assert src_video.status in ("produced", "awaiting_approval", "approved")
        assert summary.get("approval_status") in ("awaiting_approval", "approved")


def test_trigger_daily_pipeline_stop_after_production_ends_at_studio(tmp_path):
    from viralpanel.models import Publication

    eng = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(eng)
    factory = sessionmaker(bind=eng, expire_on_commit=False)
    locker = IdempotencyManager(client=fakeredis.FakeRedis())

    discovery, scripting, studio, supervision, publishing = build_default_services(
        mock=True,
        stop_after="production",
    )
    assert supervision is None
    assert publishing is None

    storage = StorageManager(tmp_path)
    scripting.downloader.storage = storage
    studio.storage = storage

    res = trigger_daily_pipeline.apply(
        args=["2026-01-04"],
        kwargs={
            "session_factory": factory,
            "locker": locker,
            "discovery_service": discovery,
            "scripting_service": scripting,
            "studio_service": studio,
            "supervision_service": supervision,
            "publishing_service": publishing,
            "stop_after": "production",
        },
    ).get()

    assert res["status"] == "success"
    assert res["final_asset_id"] is not None
    assert res["approval_status"] is None
    assert res["published_count"] == 0

    with factory() as db:
        run = db.get(PipelineRun, res["run_id"])
        assert run is not None
        assert run.stage == "production"
        assert run.status == "success"
        src_video = db.get(SourceVideo, res["selected_video_id"])
        assert src_video is not None
        assert src_video.status == "produced"
        assert len(db.scalars(select(Publication)).all()) == 0


def test_pipeline_skips_visual_rejected_candidate_and_advances(tmp_path) -> None:
    from viralpanel.discovery.base import ScrapedVideoMetadata
    from viralpanel.media.visual_gate import VisualQualityResult

    eng = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(eng)
    factory = sessionmaker(bind=eng, expire_on_commit=False)
    locker = IdempotencyManager(client=fakeredis.FakeRedis())

    class _TwoCandidateScraper:
        def discover_trending(
            self,
            hashtags: list[str],
            limit: int = 20,
            seed_accounts: list[str] | None = None,
            search_queries: list[str] | None = None,
        ) -> list[ScrapedVideoMetadata]:
            return [
                ScrapedVideoMetadata(
                    platform="tiktok",
                    url="https://tiktok.com/@bad/video/1",
                    author="bad",
                    duration_seconds=30,
                    views=5000000,
                    likes=400000,
                    comments=10000,
                    shares=5000,
                    title="Clean science",
                ),
                ScrapedVideoMetadata(
                    platform="tiktok",
                    url="https://tiktok.com/@good/video/2",
                    author="good",
                    duration_seconds=30,
                    views=100000,
                    likes=5000,
                    comments=100,
                    shares=50,
                    title="Clean science",
                ),
            ]

    created_files: list = []

    class _TempDownloader:
        def fetch(self, run_id: str, url: str):
            tag = "bad" if "bad" in url else "good"
            v = tmp_path / f"{tag}_source.mp4"
            a = tmp_path / f"{tag}_audio.wav"
            v.write_bytes(b"video")
            a.write_bytes(b"audio")
            created_files.append((tag, v, a))
            return v, a

    class _RejectFirstVisualGate:
        def evaluate(self, video_path):
            if "bad" in video_path.name:
                return VisualQualityResult(
                    approved=False,
                    reason="hard_subs",
                    checked_at="2026-12-02T00:00:00+00:00",
                    metrics={"subtitle_ratio": 0.75},
                    error=None,
                )
            return VisualQualityResult(
                approved=True,
                reason=None,
                checked_at="2026-12-02T00:00:01+00:00",
                metrics={"subtitle_ratio": 0.0},
                error=None,
            )

    discovery, scripting, studio, _, _ = build_default_services(mock=True, stop_after="production")
    discovery.scraper = _TwoCandidateScraper()
    scripting.downloader = _TempDownloader()
    scripting.visual_gate = _RejectFirstVisualGate()
    storage = StorageManager(tmp_path)
    studio.storage = storage

    res = trigger_daily_pipeline.apply(
        args=["2026-01-05"],
        kwargs={
            "session_factory": factory,
            "locker": locker,
            "discovery_service": discovery,
            "scripting_service": scripting,
            "studio_service": studio,
            "stop_after": "production",
        },
    ).get()

    assert res["status"] == "success"

    # 1st candidate temporary files were cleaned up
    bad_video, bad_audio = created_files[0][1], created_files[0][2]
    assert not bad_video.exists()
    assert not bad_audio.exists()

    with factory() as db:
        run = db.get(PipelineRun, res["run_id"])
        assert run is not None
        assert run.run_metadata["selected_video_url"] == "https://www.tiktok.com/@good/video/2"
        assert run.run_metadata["skipped_candidates"] == ["https://www.tiktok.com/@bad/video/1"]
        assert run.run_metadata["candidate_attempts"] == 2

        bad_src = db.scalar(select(SourceVideo).where(SourceVideo.url == "https://www.tiktok.com/@bad/video/1"))
        assert bad_src is not None
        assert bad_src.status == "skipped_hard_subs"
        assert bad_src.metrics["visual_quality_gate"]["reason"] == "hard_subs"
        assert bad_src.metrics["visual_quality_gate"]["metrics"]["subtitle_ratio"] == 0.75



