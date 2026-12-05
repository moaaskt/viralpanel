from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from tests.test_migrations import get_verified_test_db_url, is_ci, is_postgres_available
from viralpanel.database import Base
from viralpanel.discovery.service import DiscoveryService
from viralpanel.discovery.tiktok import MockDiscoveryScraper
from viralpanel.models import SourceVideo


def _make_session():
    eng = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(eng)
    return sessionmaker(bind=eng, expire_on_commit=False)


def test_discovery_collects_30_videos_and_selects_best_pending():
    factory = _make_session()
    now = datetime(2026, 11, 5, 12, 0, tzinfo=timezone.utc)
    service = DiscoveryService(scraper=MockDiscoveryScraper(base_now=now))

    with factory() as db:
        candidates, best = service.run_discovery_cycle(db=db, limit=30, now=now)
        assert len(candidates) == 30
        assert best is not None
        assert best.status == "analyzing"
        assert best.reservation_token is not None and len(best.reservation_token) == 32
        assert best.lease_expires_at is not None
        assert best.score == candidates[0].score

        # Se marcarmos o melhor como 'processed', a próxima seleção pega o segundo melhor
        best.status = "processed"
        db.commit()

        next_best = service.select_best_candidate(db=db)
        assert next_best is not None
        assert next_best.id != best.id
        assert next_best.status == "analyzing"
        assert next_best.score == candidates[1].score


def test_select_best_candidate_recovers_expired_lease_and_respects_active_lease():
    factory = _make_session()
    now = datetime.now(timezone.utc)
    service = DiscoveryService(scraper=MockDiscoveryScraper(base_now=now))

    with factory() as db:
        active_video = SourceVideo(
            url="https://www.tiktok.com/@a/video/active-lease",
            author="a",
            score=99.0,
            status="analyzing",
            reservation_token="active-tok",
            lease_expires_at=now + timedelta(minutes=10),
            claimed_run_id="run-live",
        )
        expired_video = SourceVideo(
            url="https://www.tiktok.com/@b/video/expired-lease",
            author="b",
            score=80.0,
            status="analyzing",
            reservation_token="expired-tok",
            lease_expires_at=now - timedelta(minutes=5),
            claimed_run_id="run-dead",
        )
        db.add_all([active_video, expired_video])
        db.commit()

        picked = service.select_best_candidate(db=db, lease_seconds=600, run_id="run-recovery")
        assert picked is not None
        assert picked.id == expired_video.id
        assert picked.status == "analyzing"
        assert picked.reservation_token is not None
        assert picked.reservation_token != "expired-tok"
        assert picked.claimed_run_id == "run-recovery"
        assert picked.lease_expires_at is not None


def test_fencing_token_blocks_stale_reservation_update():
    from viralpanel.discovery.service import StaleReservationError

    factory = _make_session()
    now = datetime.now(timezone.utc)
    service = DiscoveryService(scraper=MockDiscoveryScraper(base_now=now))

    with factory() as db:
        sv = SourceVideo(
            url="https://www.tiktok.com/@fence/video/1",
            author="fence",
            score=90.0,
            status="pending",
        )
        db.add(sv)
        db.commit()

        first_claim = service.select_best_candidate(db=db, lease_seconds=300, run_id="run-1")
        assert first_claim is not None
        stale_token = first_claim.reservation_token
        assert stale_token is not None

        # Simula expiração de lease e tomada por Worker 2
        first_claim.lease_expires_at = now - timedelta(seconds=30)
        db.commit()

        second_claim = service.select_best_candidate(db=db, lease_seconds=300, run_id="run-2")
        assert second_claim is not None
        fresh_token = second_claim.reservation_token
        assert fresh_token != stale_token

        # Worker 1 com token obsoleto não pode atualizar nem liberar a reserva
        with pytest.raises(StaleReservationError):
            service.update_candidate_fenced(
                db=db,
                source_id=sv.id,
                expected_token=stale_token,
                status="scripted",
            )
        with pytest.raises(StaleReservationError):
            service.release_candidate(db=db, source_id=sv.id, expected_token=stale_token)

        refreshed = db.get(SourceVideo, sv.id)
        assert refreshed is not None
        assert refreshed.status == "analyzing"
        assert refreshed.reservation_token == fresh_token
        assert refreshed.claimed_run_id == "run-2"

        # Worker 2 com token válido consegue atualizar
        updated = service.update_candidate_fenced(
            db=db,
            source_id=sv.id,
            expected_token=fresh_token,
            status="scripted",
        )
        assert updated.status == "scripted"


def test_postgres_select_best_candidate_two_sessions_skip_locked_and_expired_lease():
    if not is_postgres_available():
        msg = "PostgreSQL test database 'viralpanel_test' is unavailable via TEST_DATABASE_URL."
        if is_ci():
            pytest.fail(f"CI CONNECTIVITY FAILURE: {msg}")
        pytest.skip(msg)

    test_url = get_verified_test_db_url()
    engine = create_engine(test_url, pool_size=4)
    Base.metadata.create_all(engine)
    SessionFactory = sessionmaker(bind=engine, expire_on_commit=False)
    service = DiscoveryService(scraper=MockDiscoveryScraper())
    prefix = "https://www.tiktok.com/@pgtest_skip_locked/video/"

    try:
        with SessionFactory() as setup_db:
            setup_db.query(SourceVideo).filter(SourceVideo.url.like(f"{prefix}%")).delete(
                synchronize_session=False
            )
            v1 = SourceVideo(url=f"{prefix}1", author="pg1", score=1000.0, status="pending")
            v2 = SourceVideo(url=f"{prefix}2", author="pg2", score=999.0, status="pending")
            setup_db.add_all([v1, v2])
            setup_db.commit()
            v1_id, v2_id = v1.id, v2.id

        # Sessão 1 abre transação e trava o candidato #1 com FOR UPDATE SKIP LOCKED
        with SessionFactory() as s1:
            locked = s1.scalar(
                select(SourceVideo)
                .where(SourceVideo.status == "pending", SourceVideo.score > 0.0)
                .order_by(SourceVideo.score.desc())
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            assert locked is not None
            assert locked.id == v1_id

            # Sessão 2 executa concorrentemente e deve pular v1 (travado) e reservar v2
            with SessionFactory() as s2:
                picked_by_s2 = service.select_best_candidate(
                    db=s2, lease_seconds=300, run_id="pg-worker-2"
                )
                assert picked_by_s2 is not None
                assert picked_by_s2.id == v2_id
                assert picked_by_s2.status == "analyzing"
                assert picked_by_s2.claimed_run_id == "pg-worker-2"
                assert picked_by_s2.reservation_token is not None

            # Libera trava em s1 sem reservar v1
            s1.rollback()

        # Sessão 3 agora consegue pegar v1
        with SessionFactory() as s3:
            picked_by_s3 = service.select_best_candidate(
                db=s3, lease_seconds=300, run_id="pg-worker-1"
            )
            assert picked_by_s3 is not None
            assert picked_by_s3.id == v1_id
            assert picked_by_s3.status == "analyzing"

            # Simula expiração de lease de v2 no PostgreSQL e valida recuperação
            v2_row = s3.get(SourceVideo, v2_id)
            assert v2_row is not None
            old_tok = v2_row.reservation_token
            v2_row.lease_expires_at = datetime.now(timezone.utc) - timedelta(minutes=2)
            s3.commit()

            recovered = service.select_best_candidate(
                db=s3, lease_seconds=300, run_id="pg-worker-3"
            )
            assert recovered is not None
            assert recovered.id == v2_id
            assert recovered.claimed_run_id == "pg-worker-3"
            assert recovered.reservation_token != old_tok
    finally:
        with SessionFactory() as cleanup_db:
            cleanup_db.query(SourceVideo).filter(SourceVideo.url.like(f"{prefix}%")).delete(
                synchronize_session=False
            )
            cleanup_db.commit()
        engine.dispose()


def test_discovery_deduplicates_existing_urls():
    factory = _make_session()
    now = datetime(2026, 11, 5, 12, 0, tzinfo=timezone.utc)
    service = DiscoveryService(scraper=MockDiscoveryScraper(base_now=now))

    with factory() as db:
        service.collect_and_rank(db=db, limit=30, now=now)
        service.collect_and_rank(db=db, limit=30, now=now)
        total = db.scalars(select(SourceVideo)).all()
        assert len(total) == 30


def test_mock_discovery_uses_zunto_defaults():
    from viralpanel.discovery.scoring import DiscoverySettings

    defaults = DiscoverySettings()
    scraper = MockDiscoveryScraper()
    items = scraper.discover_trending(limit=5)
    assert len(items) == 5
    assert "curiosidades" in defaults.hashtags
    assert "vocesabia" in defaults.seed_accounts

