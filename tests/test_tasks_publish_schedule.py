"""Testes dos helpers de tasks.py: grade de postagem, slots e ocupação."""
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

fakeredis = pytest.importorskip("fakeredis")

from viralpanel.database import Base
from viralpanel.idempotency import IdempotencyManager
from viralpanel.models import Asset, Publication, Script, SourceVideo
from viralpanel.publishing.service import PublishingService
from viralpanel.publishing.tiktok import TikTokPublisher
from viralpanel.tasks import (
    _resolve_publish_schedule,
    _resolve_studio_layout,
    _resolve_studio_layout_fallback,
)

TZ = ZoneInfo("America/Sao_Paulo")
# 2026-12-11 é sexta-feira; 2026-12-12 é sábado; 2026-12-13 é domingo.
FRIDAY_06H = datetime(2026, 12, 11, 6, 0, tzinfo=TZ)
SATURDAY_06H = datetime(2026, 12, 12, 6, 0, tzinfo=TZ)


def _make_db():
    eng = create_engine(
        "sqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(eng)
    return sessionmaker(bind=eng, expire_on_commit=False)


def _setup_db_with_asset(tmp_path):
    factory = _make_db()
    video_file = tmp_path / "final_reaction_9x16.mp4"
    video_file.write_bytes(b"MOCKMP4DATA")
    with factory() as db:
        src = SourceVideo(
            url="https://www.tiktok.com/@creator/video/101",
            author="creator",
            score=110.0,
            status="approved",
        )
        db.add(src)
        db.flush()
        script = Script(
            source_video_id=src.id,
            hook="Comece hoje, não espere a segunda-feira.",
            script_text="Comece hoje, não espere a segunda-feira.",
            version=1,
        )
        db.add(script)
        db.flush()
        asset = Asset(
            script_id=script.id,
            asset_type="final_video",
            file_path=str(video_file),
            duration_seconds=18.0,
        )
        db.add(asset)
        db.commit()
        return factory, asset.id, script.id


def _occupy(db, platform, when, status="scheduled"):
    db.add(
        Publication(
            asset_id="asset-x",
            platform=platform,
            scheduled_for=when,
            status=status,
        )
    )
    db.commit()


def test_resolve_studio_layout_defaults_to_reaction_with_full_avatar_fallback():
    assert _resolve_studio_layout() == "reaction"
    assert _resolve_studio_layout_fallback() == "full_avatar"


def test_resolve_studio_layout_invalid_values_fall_back(monkeypatch):
    fake = SimpleNamespace(
        cfg={"studio": {"layout": "side_by_side", "layout_fallback": "diagonal"}}
    )
    monkeypatch.setattr(
        "viralpanel.scripting.zunto.load_default_zunto_profile", lambda: fake
    )
    assert _resolve_studio_layout() == "reaction"
    assert _resolve_studio_layout_fallback() is None


def test_resolve_publish_schedule_weekday_slots():
    """Sexta às 06:00: TikTok 08:00, YouTube 12:30, Instagram 12:00 (grade seg-sex)."""
    schedule = _resolve_publish_schedule("video-1", now=FRIDAY_06H)
    assert schedule == {
        "tiktok": datetime(2026, 12, 11, 8, 0, tzinfo=TZ),
        "youtube": datetime(2026, 12, 11, 12, 30, tzinfo=TZ),
        "instagram": datetime(2026, 12, 11, 12, 0, tzinfo=TZ),
        # Facebook: mesmo horário do Instagram, só o horário pretendido
        # (não há publicador de Facebook no pipeline).
        "facebook": datetime(2026, 12, 11, 12, 0, tzinfo=TZ),
    }
    for slot in schedule.values():
        assert slot.tzinfo is not None


def test_resolve_publish_schedule_weekend_slots():
    """Sábado às 06:00: grade de fim de semana (TikTok 11:00, YouTube 11:00, Instagram 11:00)."""
    schedule = _resolve_publish_schedule("video-1", now=SATURDAY_06H)
    assert schedule == {
        "tiktok": datetime(2026, 12, 12, 11, 0, tzinfo=TZ),
        "youtube": datetime(2026, 12, 12, 11, 0, tzinfo=TZ),
        "instagram": datetime(2026, 12, 12, 11, 0, tzinfo=TZ),
        "facebook": datetime(2026, 12, 12, 11, 0, tzinfo=TZ),
    }


def test_resolve_publish_schedule_past_slots_skipped_same_day():
    """Sábado às 13:00: slots passados são pulados; os futuros do dia valem.

    TikTok 15:00 e Instagram 14:00 ainda hoje; YouTube só tem 11:00 no
    fim de semana, então vai para domingo 11:00.
    """
    now = datetime(2026, 12, 12, 13, 0, tzinfo=TZ)
    schedule = _resolve_publish_schedule("video-1", now=now)
    assert schedule == {
        "tiktok": datetime(2026, 12, 12, 15, 0, tzinfo=TZ),
        "youtube": datetime(2026, 12, 13, 11, 0, tzinfo=TZ),
        "instagram": datetime(2026, 12, 12, 14, 0, tzinfo=TZ),
        "facebook": datetime(2026, 12, 12, 14, 0, tzinfo=TZ),
    }


def test_resolve_publish_schedule_all_slots_past_go_to_next_day():
    """Sábado às 21:00: todos os slots de hoje passaram — tudo para domingo."""
    now = datetime(2026, 12, 12, 21, 0, tzinfo=TZ)
    schedule = _resolve_publish_schedule("video-1", now=now)
    assert schedule == {
        "tiktok": datetime(2026, 12, 13, 11, 0, tzinfo=TZ),
        "youtube": datetime(2026, 12, 13, 11, 0, tzinfo=TZ),
        "instagram": datetime(2026, 12, 13, 11, 0, tzinfo=TZ),
        "facebook": datetime(2026, 12, 13, 11, 0, tzinfo=TZ),
    }


def test_resolve_publish_schedule_accepts_utc_now():
    """O `now` pode vir em UTC; a comparação é feita no fuso do perfil."""
    now_utc = datetime(2026, 12, 11, 9, 0, tzinfo=timezone.utc)  # 06:00 -03:00 (sexta)
    schedule = _resolve_publish_schedule("video-1", now=now_utc)
    assert schedule["tiktok"] == datetime(2026, 12, 11, 8, 0, tzinfo=TZ)


def test_occupied_slot_is_skipped():
    """Slot do TikTok 08:00 de sexta já agendado: próximo livre é 12:30."""
    factory = _make_db()
    with factory() as db:
        _occupy(db, "tiktok", datetime(2026, 12, 11, 8, 0, tzinfo=TZ))
        schedule = _resolve_publish_schedule("video-2", now=FRIDAY_06H, db=db)
    assert schedule["tiktok"] == datetime(2026, 12, 11, 12, 30, tzinfo=TZ)
    assert schedule["youtube"] == datetime(2026, 12, 11, 12, 30, tzinfo=TZ)
    assert schedule["instagram"] == datetime(2026, 12, 11, 12, 0, tzinfo=TZ)


def test_all_today_slots_occupied_goes_to_tomorrow():
    """Os 3 slots do TikTok de sexta ocupados: primeiro slot de sábado (11:00)."""
    factory = _make_db()
    with factory() as db:
        for hour, minute in ((8, 0), (12, 30), (19, 30)):
            _occupy(db, "tiktok", datetime(2026, 12, 11, hour, minute, tzinfo=TZ))
        schedule = _resolve_publish_schedule("video-2", now=FRIDAY_06H, db=db)
    assert schedule["tiktok"] == datetime(2026, 12, 12, 11, 0, tzinfo=TZ)


def test_failed_publication_does_not_occupy_slot():
    """Publicação 'failed' (ex.: recusa do TikTok p/ agendamento) não reserva o slot."""
    factory = _make_db()
    with factory() as db:
        _occupy(
            db,
            "tiktok",
            datetime(2026, 12, 11, 8, 0, tzinfo=TZ),
            status="failed",
        )
        schedule = _resolve_publish_schedule("video-2", now=FRIDAY_06H, db=db)
    assert schedule["tiktok"] == datetime(2026, 12, 11, 8, 0, tzinfo=TZ)


def test_pending_reconciliation_occupies_slot():
    """'pending_reconciliation' é conservador: pode ter agendado, então ocupa."""
    factory = _make_db()
    with factory() as db:
        _occupy(
            db,
            "tiktok",
            datetime(2026, 12, 11, 8, 0, tzinfo=TZ),
            status="pending_reconciliation",
        )
        schedule = _resolve_publish_schedule("video-2", now=FRIDAY_06H, db=db)
    assert schedule["tiktok"] == datetime(2026, 12, 11, 12, 30, tzinfo=TZ)


def test_tiktok_future_slot_is_refused_and_stays_free(tmp_path):
    """Slot futuro do TikTok: o publicador recusa (fail-closed) sem publicar,
    registra a tentativa como 'failed' com o horário pretendido — e o slot
    continua livre p/ o próximo vídeo, porque 'failed' não ocupa."""
    factory, asset_id, script_id = _setup_db_with_asset(tmp_path)
    service = PublishingService(
        publishers={
            "tiktok": TikTokPublisher(
                access_token="tok",
                refresh_token="ref",
                client_key=None,
                client_secret=None,
                poll_interval=0,
            )
        },
        locker=IdempotencyManager(client=fakeredis.FakeRedis()),
    )
    with factory() as db:
        schedule = _resolve_publish_schedule("video-1", now=FRIDAY_06H, db=db)
        assert schedule["tiktok"] == datetime(2026, 12, 11, 8, 0, tzinfo=TZ)
        asset = db.get(Asset, asset_id)
        script = db.get(Script, script_id)
        with patch("urllib.request.urlopen", side_effect=AssertionError("não deve chamar a API")):
            pubs = service.publish_asset(db=db, asset=asset, script=script, schedule=schedule)
        assert len(pubs) == 1
        assert pubs[0].platform == "tiktok"
        assert pubs[0].status == "failed"
        # O SQLite devolve o horário sem tzinfo; no Postgres ele volta aware.
        # O instante é o mesmo: o slot pretendido das 08:00 de sexta.
        stored = pubs[0].scheduled_for
        if stored.tzinfo is None:
            stored = stored.replace(tzinfo=TZ)
        assert stored == datetime(2026, 12, 11, 8, 0, tzinfo=TZ)
        # A recusa não ocupa o slot: o próximo vídeo pega o mesmo horário.
        again = _resolve_publish_schedule("video-2", now=FRIDAY_06H, db=db)
        assert again["tiktok"] == datetime(2026, 12, 11, 8, 0, tzinfo=TZ)
