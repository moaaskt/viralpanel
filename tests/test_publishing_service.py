import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock

import pytest

fakeredis = pytest.importorskip("fakeredis")

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from viralpanel.config import Settings
from viralpanel.database import Base
from viralpanel.idempotency import IdempotencyManager
from viralpanel.models import Asset, Publication, Script, SourceVideo
from viralpanel.publishing.base import BasePublisher, MockPublisher, PublicationResult
from viralpanel.publishing.facebook import FacebookPublisher
from viralpanel.publishing.metadata import PostMetadata
from viralpanel.publishing.service import PublishingService
from viralpanel.publishing.tiktok import TikTokPublisher
from viralpanel.telegram.client import MockTelegramClient
from viralpanel.telegram.notifier import TelegramNotifier


def _make_locker(redis_client=None) -> IdempotencyManager:
    return IdempotencyManager(client=redis_client or fakeredis.FakeRedis())


def _setup_db_with_asset(tmp_path):
    eng = create_engine(
        "sqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(eng)
    factory = sessionmaker(bind=eng, expire_on_commit=False)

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
            script_text="Comece hoje, não espere a segunda-feira. Pequenas vitórias consistentes geram grandes transformações.",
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


class CountingPublisher(BasePublisher):
    def __init__(
        self,
        platform_name: str,
        delay_seconds: float = 0.0,
        exc_to_raise: Exception | None = None,
        custom_result: PublicationResult | None = None,
    ):
        self.platform_name = platform_name
        self.delay_seconds = delay_seconds
        self.exc_to_raise = exc_to_raise
        self.custom_result = custom_result
        self.call_count = 0
        self.calls: list[dict] = []
        self._lock = threading.Lock()

    def publish(
        self,
        video_path: Path,
        metadata: PostMetadata,
        scheduled_for: datetime | None = None,
    ) -> PublicationResult:
        with self._lock:
            self.call_count += 1
            idx = self.call_count
            self.calls.append({"metadata": metadata, "scheduled_for": scheduled_for})
        if self.delay_seconds > 0:
            time.sleep(self.delay_seconds)
        if self.exc_to_raise is not None:
            raise self.exc_to_raise
        if self.custom_result is not None:
            return self.custom_result
        return PublicationResult(
            success=True,
            platform=self.platform_name,
            publication_id=f"{self.platform_name}-{idx}",
            url=f"https://{self.platform_name}.example.com/post/{idx}",
            status="scheduled" if scheduled_for else "published",
            scheduled_for=scheduled_for,
        )


def test_publishing_service_persists_publications(tmp_path):
    factory, asset_id, script_id = _setup_db_with_asset(tmp_path)
    tg_client = MockTelegramClient()
    notifier = TelegramNotifier(client=tg_client)

    service = PublishingService(
        publishers={
            "tiktok": MockPublisher("tiktok"),
            "instagram": MockPublisher("instagram"),
            "youtube": MockPublisher("youtube"),
        },
        notifier=notifier,
        locker=_make_locker(),
    )

    with factory() as db:
        asset = db.get(Asset, asset_id)
        script = db.get(Script, script_id)
        publications = service.publish_asset(db=db, asset=asset, script=script)

        assert len(publications) == 3
        platforms = {p.platform for p in publications}
        assert platforms == {"tiktok", "instagram", "youtube"}

        db_pubs = db.scalars(
            select(Publication).where(Publication.asset_id == asset.id)
        ).all()
        assert len(db_pubs) == 3
        for pub in db_pubs:
            assert pub.status == "published"
            assert pub.url is not None
            assert pub.published_at is not None

        assert len(tg_client.messages) == 1
        msg = tg_client.messages[0]["text"]
        assert "Vídeo Publicado com Sucesso" in msg
        assert "Tiktok:" in msg
        assert "Instagram:" in msg
        assert "Youtube:" in msg


def test_publishing_service_filters_platforms_accurately(tmp_path):
    factory, asset_id, script_id = _setup_db_with_asset(tmp_path)
    tt = CountingPublisher("tiktok")
    ig = CountingPublisher("instagram")
    yt = CountingPublisher("youtube")

    service = PublishingService(
        publishers={"tiktok": tt, "instagram": ig, "youtube": yt},
        locker=_make_locker(),
    )

    with factory() as db:
        asset = db.get(Asset, asset_id)
        script = db.get(Script, script_id)

        pubs_tt = service.publish_asset(
            db=db, asset=asset, script=script, platforms=["tiktok"]
        )
        assert [p.platform for p in pubs_tt] == ["tiktok"]
        assert tt.call_count == 1
        assert ig.call_count == 0
        assert yt.call_count == 0

        # Deduplicates aliases ("reels" -> "instagram") and skips unrequested platforms
        pubs_rest = service.publish_asset(
            db=db,
            asset=asset,
            script=script,
            platforms=["instagram", "reels", "shorts"],
        )
        assert [p.platform for p in pubs_rest] == ["instagram", "youtube"]
        assert tt.call_count == 1
        assert ig.call_count == 1
        assert yt.call_count == 1

        with pytest.raises(ValueError, match="Plataforma desconhecida"):
            service.publish_asset(
                db=db, asset=asset, script=script, platforms=["orkut"]
            )


def test_publishing_service_isolates_per_platform_failures(tmp_path):
    factory, asset_id, script_id = _setup_db_with_asset(tmp_path)
    tg_client = MockTelegramClient()
    notifier = TelegramNotifier(client=tg_client)

    tt = CountingPublisher("tiktok")
    ig_boom = CountingPublisher(
        "instagram", exc_to_raise=RuntimeError("Meta Graph 500 internal error")
    )
    yt = CountingPublisher("youtube")

    service = PublishingService(
        publishers={"tiktok": tt, "instagram": ig_boom, "youtube": yt},
        notifier=notifier,
        locker=_make_locker(),
    )

    with factory() as db:
        asset = db.get(Asset, asset_id)
        script = db.get(Script, script_id)
        pubs = service.publish_asset(db=db, asset=asset, script=script)

        by_platform = {p.platform: p for p in pubs}
        assert by_platform["tiktok"].status == "published"
        assert by_platform["instagram"].status == "failed"
        assert by_platform["instagram"].published_at is None
        assert by_platform["youtube"].status == "published"

        assert len(tg_client.messages) == 1
        msg = tg_client.messages[0]["text"]
        assert "Tiktok:" in msg
        assert "Youtube:" in msg
        assert "Instagram:" not in msg


def test_publishing_service_uncertain_timeout_persists_pending_reconciliation_and_blocks_reupload(
    tmp_path,
):
    factory, asset_id, script_id = _setup_db_with_asset(tmp_path)
    shared_redis = fakeredis.FakeRedis()
    locker = _make_locker(shared_redis)

    tt_timeout = CountingPublisher(
        "tiktok", exc_to_raise=TimeoutError("Uncertain PUT upload timeout")
    )
    ig_result_timeout = CountingPublisher(
        "instagram",
        custom_result=PublicationResult(
            success=False,
            platform="instagram",
            publication_id="creation_uncertain_1",
            status="pending_reconciliation",
            error_message="Timeout on media_publish",
        ),
    )
    yt_ok = CountingPublisher("youtube")

    service = PublishingService(
        publishers={
            "tiktok": tt_timeout,
            "instagram": ig_result_timeout,
            "youtube": yt_ok,
        },
        locker=locker,
    )

    with factory() as db:
        asset = db.get(Asset, asset_id)
        script = db.get(Script, script_id)
        pubs_first = service.publish_asset(db=db, asset=asset, script=script)

        statuses = {p.platform: p.status for p in pubs_first}
        assert statuses == {
            "tiktok": "pending_reconciliation",
            "instagram": "pending_reconciliation",
            "youtube": "published",
        }
        assert tt_timeout.call_count == 1
        assert ig_result_timeout.call_count == 1
        assert yt_ok.call_count == 1

        # Second invocation: BOTH pending_reconciliation AND published MUST block automatic re-upload
        pubs_retry = service.publish_asset(db=db, asset=asset, script=script)
        assert pubs_retry == []
        assert tt_timeout.call_count == 1
        assert ig_result_timeout.call_count == 1
        assert yt_ok.call_count == 1

        all_rows = db.scalars(
            select(Publication).where(Publication.asset_id == asset_id)
        ).all()
        assert len(all_rows) == 3


def test_publishing_service_atomic_idempotency_lock_blocks_concurrent_publications(
    tmp_path,
):
    db_path = tmp_path / "concurrent_pub.db"
    eng = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False, "timeout": 10},
    )
    Base.metadata.create_all(eng)
    factory = sessionmaker(bind=eng, expire_on_commit=False)

    video_file = tmp_path / "concurrent_reaction_9x16.mp4"
    video_file.write_bytes(b"MOCKMP4DATA")

    with factory() as db:
        src = SourceVideo(
            url="https://www.tiktok.com/@creator/video/999",
            author="creator",
            score=120.0,
            status="approved",
        )
        db.add(src)
        db.flush()
        script_row = Script(
            source_video_id=src.id,
            hook="Gancho concorrente.",
            script_text="Texto concorrente completo.",
            version=1,
        )
        db.add(script_row)
        db.flush()
        asset_row = Asset(
            script_id=script_row.id,
            asset_type="final_video",
            file_path=str(video_file),
            duration_seconds=18.0,
        )
        db.add(asset_row)
        db.commit()
        asset_id, script_id = asset_row.id, script_row.id

    shared_redis = fakeredis.FakeRedis()

    slow_tt = CountingPublisher("tiktok", delay_seconds=0.1)
    service_a = PublishingService(
        publishers={"tiktok": slow_tt},
        locker=_make_locker(shared_redis),
    )
    service_b = PublishingService(
        publishers={"tiktok": slow_tt},
        locker=_make_locker(shared_redis),
    )

    barrier = threading.Barrier(2)
    results = []
    errors = []

    def worker(svc: PublishingService):
        try:
            with factory() as session:
                a = session.get(Asset, asset_id)
                s = session.get(Script, script_id)
                barrier.wait(timeout=5)
                pubs = svc.publish_asset(db=session, asset=a, script=s, platforms=["tiktok"])
                results.append(len(pubs))
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    t1 = threading.Thread(target=worker, args=(service_a,))
    t2 = threading.Thread(target=worker, args=(service_b,))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    try:
        assert errors == []
        assert sorted(results) == [0, 1]
        assert slow_tt.call_count == 1

        with factory() as db:
            rows = db.scalars(
                select(Publication).where(
                    Publication.asset_id == asset_id, Publication.platform == "tiktok"
                )
            ).all()
            assert len(rows) == 1
            assert rows[0].status == "published"
    finally:
        eng.dispose()


def test_publishing_service_executes_select_for_update_on_postgresql_dialect(tmp_path):
    """Em dialeto postgresql, adquire row-level lock SELECT ... FOR UPDATE em Asset antes de checar Publication."""
    _, asset_id, script_id = _setup_db_with_asset(tmp_path)

    executed_statements = []
    mock_db = MagicMock()
    pg_bind = MagicMock()
    pg_bind.dialect.name = "postgresql"
    mock_db.get_bind.return_value = pg_bind

    def capture_execute(stmt, *args, **kwargs):
        executed_statements.append(stmt)
        res = MagicMock()
        res.scalar_one_or_none.return_value = MagicMock(id=asset_id)
        return res

    mock_db.execute.side_effect = capture_execute
    mock_scalars_result = MagicMock()
    mock_scalars_result.first.return_value = None
    mock_db.scalars.return_value = mock_scalars_result

    asset = Asset(
        id=asset_id,
        script_id=script_id,
        asset_type="final_video",
        file_path=str(tmp_path / "final_reaction_9x16.mp4"),
        duration_seconds=18.0,
    )
    script = Script(
        id=script_id,
        source_video_id="src-1",
        hook="Gancho",
        script_text="Texto completo",
        version=1,
    )

    tt = CountingPublisher("tiktok")
    service = PublishingService(
        publishers={"tiktok": tt},
        locker=_make_locker(),
    )
    pubs = service.publish_asset(
        db=mock_db, asset=asset, script=script, platforms=["tiktok"]
    )

    assert len(pubs) == 1
    assert len(executed_statements) == 1
    compiled_sql = str(executed_statements[0].compile())
    assert "FOR UPDATE" in compiled_sql.upper()
    assert "ASSETS" in compiled_sql.upper()


def test_publishing_service_fail_closed_when_no_platform_configured(monkeypatch):
    """Com PIPELINE_MOCK_MODE=false e nenhuma plataforma configurada, PublishingService levanta ValueError."""
    settings_no_creds = Settings(
        pipeline_mock_mode=False,
        tiktok_access_token=None,
        instagram_access_token=None,
        instagram_account_id=None,
        facebook_page_id=None,
        facebook_page_access_token=None,
        youtube_client_id=None,
        youtube_client_secret=None,
        youtube_refresh_token=None,
        _env_file=None,
    )
    monkeypatch.setattr(
        "viralpanel.publishing.service.get_settings",
        lambda: settings_no_creds,
        raising=False,
    )
    monkeypatch.setattr("viralpanel.publishing.auth.get_settings", lambda: settings_no_creds)

    with pytest.raises(ValueError, match="At least one publishing platform must be configured"):
        PublishingService()


def test_publishing_service_instantiates_only_configured_platforms_without_mocks(monkeypatch):
    """Com PIPELINE_MOCK_MODE=false, instancia apenas plataformas configuradas sem MockPublisher."""
    settings_partial = Settings(
        pipeline_mock_mode=False,
        tiktok_access_token="real-tiktok-token",
        instagram_access_token=None,
        instagram_account_id=None,
        facebook_page_id=None,
        facebook_page_access_token=None,
        youtube_client_id=None,
        youtube_client_secret=None,
        youtube_refresh_token=None,
        _env_file=None,
    )
    monkeypatch.setattr(
        "viralpanel.publishing.service.get_settings",
        lambda: settings_partial,
        raising=False,
    )
    monkeypatch.setattr("viralpanel.publishing.auth.get_settings", lambda: settings_partial)
    monkeypatch.setattr("viralpanel.publishing.tiktok.get_settings", lambda: settings_partial)

    service = PublishingService()
    assert set(service.publishers.keys()) == {"tiktok"}
    assert isinstance(service.publishers["tiktok"], TikTokPublisher)
    assert not any(isinstance(pub, MockPublisher) for pub in service.publishers.values())


def test_publishing_service_facebook_support_idempotency_and_partial_isolation(
    tmp_path, monkeypatch
):
    """Valida publicação Facebook Pages, aliases ('fb'/'facebook_pages'), bloqueio de duplicidade e isolamento parcial."""
    # 1) Instanciação exclusiva de FacebookPublisher quando apenas Facebook está configurado em modo real
    settings_fb_only = Settings(
        pipeline_mock_mode=False,
        tiktok_access_token=None,
        instagram_access_token=None,
        instagram_account_id=None,
        facebook_page_id="fb_page_777",
        facebook_page_access_token="fb_page_tok_secret",
        youtube_client_id=None,
        youtube_client_secret=None,
        youtube_refresh_token=None,
        _env_file=None,
    )
    monkeypatch.setattr(
        "viralpanel.publishing.service.get_settings",
        lambda: settings_fb_only,
        raising=False,
    )
    monkeypatch.setattr("viralpanel.publishing.auth.get_settings", lambda: settings_fb_only)
    monkeypatch.setattr("viralpanel.publishing.facebook.get_settings", lambda: settings_fb_only)

    real_fb_service = PublishingService()
    assert set(real_fb_service.publishers.keys()) == {"facebook"}
    assert isinstance(real_fb_service.publishers["facebook"], FacebookPublisher)
    assert real_fb_service.publishers["facebook"].page_id == "fb_page_777"

    # 2) Publicação via alias ('fb'/'facebook_pages'), isolamento de falha em outra rede e bloqueio de duplicidade
    factory, asset_id, script_id = _setup_db_with_asset(tmp_path)
    fb_pub = CountingPublisher("facebook")
    ig_fail = CountingPublisher("instagram", exc_to_raise=RuntimeError("IG API 502"))

    service = PublishingService(
        publishers={"facebook": fb_pub, "instagram": ig_fail},
        locker=_make_locker(),
    )

    with factory() as db:
        asset = db.get(Asset, asset_id)
        script = db.get(Script, script_id)

        pubs = service.publish_asset(
            db=db,
            asset=asset,
            script=script,
            platforms=["fb", "facebook_pages", "instagram"],
        )
        by_plat = {p.platform: p for p in pubs}
        assert set(by_plat.keys()) == {"facebook", "instagram"}
        assert by_plat["facebook"].status == "published"
        assert by_plat["instagram"].status == "failed"
        assert fb_pub.call_count == 1
        assert ig_fail.call_count == 1

        # Re-disparo para 'facebook' deve ser bloqueado por Publication(status='published')
        dup_pubs = service.publish_asset(
            db=db, asset=asset, script=script, platforms=["facebook"]
        )
        assert dup_pubs == []
        assert fb_pub.call_count == 1

    # 3) Bloqueio de reenvio automático quando Facebook retorna pending_reconciliation
    factory2, asset_id2, script_id2 = _setup_db_with_asset(tmp_path)
    fb_uncertain = CountingPublisher(
        "facebook",
        custom_result=PublicationResult(
            success=False,
            platform="facebook",
            publication_id="fb_vid_uncertain",
            status="pending_reconciliation",
            error_message="Timeout on video_reels finish",
        ),
    )
    service_uncertain = PublishingService(
        publishers={"facebook": fb_uncertain},
        locker=_make_locker(),
    )

    with factory2() as db2:
        asset2 = db2.get(Asset, asset_id2)
        script2 = db2.get(Script, script_id2)

        first = service_uncertain.publish_asset(
            db=db2, asset=asset2, script=script2, platforms=["facebook"]
        )
        assert len(first) == 1
        assert first[0].status == "pending_reconciliation"
        assert fb_uncertain.call_count == 1

        second = service_uncertain.publish_asset(
            db=db2, asset=asset2, script=script2, platforms=["facebook"]
        )
        assert second == []
        assert fb_uncertain.call_count == 1


# ---------------------------------------------------------------------------
# Metadados salvos pelo roteirista + agendamento por plataforma (slot)
# ---------------------------------------------------------------------------
def _profile_metadata_json() -> dict:
    return {
        "topic": "animais",
        "hook": "Você sabia que uma vaca tem uma melhor amiga?",
        "facts": [
            {
                "n": 1,
                "text": "Vacas formam laços fortes e escolhem uma melhor amiga no rebanho.",
                "scene": "[BALÃO: \"Cadê minha amiga?\"]",
                "source": "Universidade de Northampton",
            }
        ],
        "loop_line": "E tudo começa com uma vaca que só queria a melhor amiga por perto.",
        "full_narration": "Você sabia que uma vaca tem uma melhor amiga? Vacas formam laços fortes.",
        "metadata": {
            "tiktok": {
                "caption": "Você sabia que as vacas têm melhor amiga?",
                "hashtags": ["curiosidades", "vocesabia", "fatos"],
            },
            "youtube": {
                "title": "🐄 A vaca tem melhor amiga",
                "description": "Um fato sobre vacas.",
                "hashtags": ["#shorts", "#curiosidades"],
            },
            "instagram": {
                "caption": "Você sabia que as vacas têm melhor amiga? Qual te surpreendeu?",
                "hashtags": ["curiosidades", "vocesabia", "fatos"],
            },
        },
    }


def test_publishing_service_uses_saved_profile_metadata(tmp_path):
    """Os publishers recebem os metadados por plataforma salvos pelo roteirista
    (script.metadata_json['profile']), não metadados regenerados."""
    factory, asset_id, script_id = _setup_db_with_asset(tmp_path)
    with factory() as db:
        script = db.get(Script, script_id)
        script.metadata_json = {"profile": _profile_metadata_json()}
        db.commit()

    tt = CountingPublisher("tiktok")
    ig = CountingPublisher("instagram")
    yt = CountingPublisher("youtube")
    service = PublishingService(
        publishers={"tiktok": tt, "instagram": ig, "youtube": yt},
        locker=_make_locker(),
    )

    with factory() as db:
        asset = db.get(Asset, asset_id)
        script = db.get(Script, script_id)
        pubs = service.publish_asset(db=db, asset=asset, script=script)

    assert len(pubs) == 3

    tt_meta = tt.calls[0]["metadata"]
    assert tt_meta.title == "Você sabia que uma vaca tem uma melhor amiga?"
    assert "Você sabia que as vacas têm melhor amiga?" in tt_meta.formatted_caption
    assert "#curiosidades" in tt_meta.formatted_caption
    assert tt_meta.hashtags == ["curiosidades", "vocesabia", "fatos"]

    yt_meta = yt.calls[0]["metadata"]
    assert yt_meta.title == "🐄 A vaca tem melhor amiga"
    assert yt_meta.description == "Um fato sobre vacas."
    assert yt_meta.hashtags == ["shorts", "curiosidades"]

    ig_meta = ig.calls[0]["metadata"]
    assert "Qual te surpreendeu?" in ig_meta.formatted_caption
    assert ig_meta.hashtags == ["curiosidades", "vocesabia", "fatos"]


def test_publishing_service_falls_back_to_generated_metadata(tmp_path):
    """Sem metadados salvos no script, o gerador é usado (compatibilidade)."""
    factory, asset_id, script_id = _setup_db_with_asset(tmp_path)
    tt = CountingPublisher("tiktok")
    service = PublishingService(
        publishers={"tiktok": tt},
        locker=_make_locker(),
    )

    with factory() as db:
        asset = db.get(Asset, asset_id)
        script = db.get(Script, script_id)
        assert not (script.metadata_json or {}).get("profile")
        pubs = service.publish_asset(db=db, asset=asset, script=script, platforms=["tiktok"])

    assert len(pubs) == 1
    assert "Comece hoje" in tt.calls[0]["metadata"].formatted_caption


def test_publishing_service_per_platform_schedule(tmp_path):
    """schedule={plataforma: horário} agenda cada plataforma no seu slot;
    plataforma sem slot é pulada (nunca publica imediatamente em massa)."""
    factory, asset_id, script_id = _setup_db_with_asset(tmp_path)
    tt = CountingPublisher("tiktok")
    ig = CountingPublisher("instagram")
    yt = CountingPublisher("youtube")
    service = PublishingService(
        publishers={"tiktok": tt, "instagram": ig, "youtube": yt},
        locker=_make_locker(),
    )

    t_tiktok = datetime(2026, 12, 12, 7, 30, tzinfo=timezone.utc)
    t_youtube = datetime(2026, 12, 12, 11, 0, tzinfo=timezone.utc)

    with factory() as db:
        asset = db.get(Asset, asset_id)
        script = db.get(Script, script_id)
        pubs = service.publish_asset(
            db=db,
            asset=asset,
            script=script,
            schedule={"tiktok": t_tiktok, "youtube": t_youtube},
        )

    assert {p.platform for p in pubs} == {"tiktok", "youtube"}
    assert ig.call_count == 0
    by_platform = {p.platform: p for p in pubs}
    assert by_platform["tiktok"].status == "scheduled"
    # SQLite descarta o tzinfo no round-trip (no PostgreSQL ele é preservado).
    assert by_platform["tiktok"].scheduled_for.replace(tzinfo=None) == t_tiktok.replace(
        tzinfo=None
    )
    assert by_platform["youtube"].status == "scheduled"
    assert by_platform["youtube"].scheduled_for.replace(tzinfo=None) == t_youtube.replace(
        tzinfo=None
    )
    assert by_platform["tiktok"].published_at is None
    assert tt.calls[0]["scheduled_for"] == t_tiktok
    assert yt.calls[0]["scheduled_for"] == t_youtube


def test_publishing_service_single_scheduled_for_applies_to_all(tmp_path):
    """Sem schedule, scheduled_for (único) continua valendo para todas."""
    factory, asset_id, script_id = _setup_db_with_asset(tmp_path)
    tt = CountingPublisher("tiktok")
    yt = CountingPublisher("youtube")
    service = PublishingService(
        publishers={"tiktok": tt, "youtube": yt},
        locker=_make_locker(),
    )

    when = datetime(2026, 12, 12, 19, 0, tzinfo=timezone.utc)
    with factory() as db:
        asset = db.get(Asset, asset_id)
        script = db.get(Script, script_id)
        pubs = service.publish_asset(
            db=db, asset=asset, script=script, scheduled_for=when
        )

    assert len(pubs) == 2
    assert all(p.status == "scheduled" for p in pubs)
    # SQLite descarta o tzinfo no round-trip (no PostgreSQL ele é preservado).
    assert all(
        p.scheduled_for.replace(tzinfo=None) == when.replace(tzinfo=None) for p in pubs
    )
