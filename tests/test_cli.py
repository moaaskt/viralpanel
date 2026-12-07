from __future__ import annotations

import pytest

from viralpanel.cli import build_parser, main


def test_cli_build_parser_supports_run_pipeline_stop_after_production():
    parser = build_parser()
    args = parser.parse_args(["run-pipeline", "--stop-after", "production"])
    assert args.command == "run-pipeline"
    assert args.stop_after == "production"


def test_cli_run_pipeline_defaults_stop_after_none():
    parser = build_parser()
    args = parser.parse_args(["run-pipeline"])
    assert args.command == "run-pipeline"
    assert args.stop_after is None


def test_cli_run_pipeline_rejects_invalid_stop_after_stage():
    parser = build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["run-pipeline", "--stop-after", "invalid-stage"])


def test_cli_run_pipeline_invokes_trigger_daily_pipeline_with_stop_after(monkeypatch):
    captured: dict = {}

    def fake_trigger(**kwargs):
        captured.update(kwargs)
        return {"status": "success", "run_id": "run-cli-001", "published_count": 0}

    monkeypatch.setattr("viralpanel.tasks.trigger_daily_pipeline", fake_trigger)

    exit_code = main(["run-pipeline", "--stop-after", "production", "--run-date", "2026-12-02"])
    assert exit_code == 0
    assert captured == {"stop_after": "production", "run_date": "2026-12-02"}


def test_cli_run_pipeline_returns_nonzero_when_pipeline_status_not_success(monkeypatch):
    monkeypatch.setattr(
        "viralpanel.tasks.trigger_daily_pipeline",
        lambda **kwargs: {"status": "failed", "run_id": "run-cli-fail"},
    )
    exit_code = main(["run-pipeline", "--stop-after", "production"])
    assert exit_code == 1


def test_cli_build_parser_supports_telegram_poll_flags():
    parser = build_parser()
    args = parser.parse_args(["telegram-poll", "--timeout", "15", "--once", "--offset", "42"])
    assert args.command == "telegram-poll"
    assert args.timeout == 15
    assert args.once is True
    assert args.offset == 42


def test_cli_telegram_poll_once_and_incremental_offset(tmp_path, monkeypatch):
    import fakeredis
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from viralpanel.config import Settings
    from viralpanel.database import Base
    from viralpanel.idempotency import IdempotencyManager
    from viralpanel.models import Asset, PipelineRun, Script, SourceVideo

    eng = create_engine(
        "sqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(eng)
    factory = sessionmaker(bind=eng, expire_on_commit=False)

    video_file = tmp_path / "poll_video.mp4"
    video_file.write_bytes(b"MP4")

    with factory() as db:
        sv = SourceVideo(
            id="sv-poll-1",
            url="https://tiktok.com/@a/video/555",
            author="@a",
            score=110.0,
            status="awaiting_approval",
        )
        db.add(sv)
        db.flush()
        sc = Script(id="sc-poll-1", source_video_id=sv.id, hook="Hook", script_text="Body", version=1)
        db.add(sc)
        db.flush()
        asset = Asset(
            id="as-poll-1",
            script_id=sc.id,
            asset_type="final_video",
            file_path=str(video_file),
            duration_seconds=20.0,
        )
        db.add(asset)
        db.flush()
        run = PipelineRun(
            id="run-poll-1",
            stage="supervision",
            status="running",
            run_metadata={
                "final_asset_id": asset.id,
                "selected_video_id": sv.id,
                "approval_status": "awaiting_approval",
            },
        )
        db.add(run)
        db.commit()

    fake_redis = fakeredis.FakeRedis()
    shared_locker = IdempotencyManager(client=fake_redis)
    get_updates_offsets: list[int | None] = []
    answered_callbacks: list[tuple[str, str]] = []
    published_platforms: list[list[str] | None] = []

    class FakePollingTelegramClient:
        def __init__(self, bot_token=None, default_chat_id=None):
            self.bot_token = bot_token
            self.default_chat_id = default_chat_id

        def get_updates(self, offset=None, timeout=30):
            get_updates_offsets.append(offset)
            if len(get_updates_offsets) == 1:
                return [
                    {
                        "update_id": 400,
                        "callback_query": {
                            "id": "cb-poll-400",
                            "data": "approve_platform:instagram:run-poll-1",
                            "message": {"chat": {"id": 888777}},
                        },
                    },
                    {
                        # Unauthorized chat update in the same batch must not crash polling or stall offset
                        "update_id": 404,
                        "callback_query": {
                            "id": "cb-intruder-404",
                            "data": "reject:run-poll-1",
                            "message": {"chat": {"id": 111222}},
                        },
                    },
                ]
            return [
                {
                    # Duplicate replay of update 400 in cycle 2 -> blocked by shared idempotency guard
                    "update_id": 400,
                    "callback_query": {
                        "id": "cb-poll-400",
                        "data": "approve_platform:instagram:run-poll-1",
                        "message": {"chat": {"id": 888777}},
                    },
                },
                {
                    "update_id": 405,
                    "callback_query": {
                        "id": "cb-poll-405",
                        "data": "approve_platform:youtube:run-poll-1",
                        "message": {"chat": {"id": 888777}},
                    },
                },
            ]

        def answer_callback_query(self, callback_query_id: str, text: str = "") -> dict:
            answered_callbacks.append((callback_query_id, text))
            return {"ok": True, "result": True}

        def send_message(self, text: str, chat_id=None, parse_mode="HTML", reply_markup=None) -> dict:
            return {"ok": True, "result": {}}

        def send_video(self, video_path, caption="", chat_id=None, parse_mode="HTML", reply_markup=None) -> dict:
            return {"ok": True, "result": {}}

    class FakePublishingService:
        def __init__(self, notifier=None):
            self.notifier = notifier

        def publish_asset(self, db, asset, script, platforms=None):
            published_platforms.append(platforms)
            return []

    poll_settings = Settings(
        telegram_bot_token="123:POLL_TOKEN",
        telegram_chat_id="888777",
        pipeline_mock_mode=False,
        _env_file=None,
    )
    monkeypatch.setattr("viralpanel.config.get_settings", lambda: poll_settings)
    monkeypatch.setattr("viralpanel.database.SessionLocal", factory)
    monkeypatch.setattr("viralpanel.idempotency.IdempotencyManager", lambda: shared_locker)
    monkeypatch.setattr("viralpanel.telegram.client.TelegramClient", FakePollingTelegramClient)
    monkeypatch.setattr("viralpanel.publishing.service.PublishingService", FakePublishingService)

    # First run with --once: processes 1 cycle, advances internal offset to 405 (404 + 1)
    exit_once = main(["telegram-poll", "--once", "--timeout", "10"])
    assert exit_once == 0
    assert get_updates_offsets == [None]
    assert published_platforms == [["instagram"]]

    # Reset call log and run 2 cycles to prove offset = last_update_id + 1 is passed to cycle 2
    get_updates_offsets.clear()
    exit_two_cycles = main(["telegram-poll", "--timeout", "5", "--max-cycles", "2"])
    assert exit_two_cycles == 0
    assert get_updates_offsets == [None, 405]
    # instagram was already deduplicated via shared_locker/processed_callbacks; only youtube newly published
    assert published_platforms == [["instagram"], ["youtube"]]

