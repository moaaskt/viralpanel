import os
import time
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from viralpanel.database import Base
from viralpanel.models import Asset, Script, SourceVideo
from viralpanel.storage import StorageManager


def _create_sqlite_session():
    eng = create_engine("sqlite://")
    Base.metadata.create_all(eng)
    return eng, Session(eng)


def test_run_dir_and_save(tmp_path):
    sm = StorageManager(tmp_path)
    p = sm.save_bytes("run1", "a.bin", b"x")
    assert p.read_bytes() == b"x"
    assert "run1" in str(p)


def test_cleanup(tmp_path):
    sm = StorageManager(tmp_path)
    sm.get_run_dir("old")
    sm.get_run_dir("new")
    old = sm.runs_dir / "old"
    t = time.time() - 10 * 86400
    os.utime(old, (t, t))
    assert sm.cleanup_old_runs(7) == 1
    assert not old.exists() and (sm.runs_dir / "new").exists()


def test_traversal_blocked(tmp_path):
    sm = StorageManager(tmp_path)
    with pytest.raises(ValueError):
        sm.get_run_dir("../../evil")


def test_cleanup_marks_removed_run_assets_as_purged(tmp_path):
    sm = StorageManager(tmp_path)
    old_file = sm.save_bytes("run-old", "final.mp4", b"old-video")
    new_file = sm.save_bytes("run-new", "final.mp4", b"new-video")

    old_run_dir = sm.runs_dir / "run-old"
    expired_mtime = time.time() - 10 * 86400
    os.utime(old_run_dir, (expired_mtime, expired_mtime))

    eng, db = _create_sqlite_session()
    try:
        sv = SourceVideo(url="https://t.co/cleanup-1")
        sc = Script(source_video=sv, script_text="ok")
        old_asset = Asset(script=sc, asset_type="final_video", file_path=str(old_file))
        new_asset = Asset(script=sc, asset_type="final_video", file_path=str(new_file))
        db.add_all([sv, sc, old_asset, new_asset])
        db.commit()

        removed = sm.cleanup_old_runs(days_retention=7, db=db)
        assert removed == 1
        assert not old_run_dir.exists()
        assert (sm.runs_dir / "run-new").exists()

        db.refresh(old_asset)
        db.refresh(new_asset)
        assert old_asset.status == "purged"
        assert old_asset.purged_at is not None
        assert new_asset.status == "active"
        assert new_asset.purged_at is None
    finally:
        db.close()
        eng.dispose()


def test_cleanup_reconciles_missing_disk_assets_idempotently(tmp_path):
    sm = StorageManager(tmp_path)
    missing_path = sm.get_run_dir("run-ghost") / "ghost.mp4"
    outside_path = tmp_path.parent / "outside_missing.mp4"

    eng, db = _create_sqlite_session()
    try:
        sv = SourceVideo(url="https://t.co/cleanup-2")
        sc = Script(source_video=sv, script_text="ok")
        orphan_asset = Asset(
            script=sc,
            asset_type="final_video",
            file_path=str(missing_path),
            status="active",
        )
        already_purged_ts = datetime(2026, 1, 1, tzinfo=timezone.utc)
        already_purged = Asset(
            script=sc,
            asset_type="source_audio",
            file_path=str(sm.get_run_dir("run-ghost") / "audio.wav"),
            status="purged",
            purged_at=already_purged_ts,
        )
        outside_asset = Asset(
            script=sc,
            asset_type="final_video",
            file_path=str(outside_path),
            status="active",
        )
        db.add_all([sv, sc, orphan_asset, already_purged, outside_asset])
        db.commit()

        removed = sm.cleanup_old_runs(days_retention=7, db=db)
        assert removed == 0

        db.refresh(orphan_asset)
        db.refresh(already_purged)
        db.refresh(outside_asset)
        assert orphan_asset.status == "purged"
        assert orphan_asset.purged_at is not None
        assert already_purged.status == "purged"
        assert already_purged.purged_at.replace(tzinfo=None) == already_purged_ts.replace(tzinfo=None)
        assert outside_asset.status == "active"
        assert outside_asset.purged_at is None
    finally:
        db.close()
        eng.dispose()


def test_cleanup_rolls_back_on_db_commit_error_and_recovers(tmp_path, monkeypatch):
    sm = StorageManager(tmp_path)
    old_file = sm.save_bytes("run-err", "final.mp4", b"video")
    old_run_dir = sm.runs_dir / "run-err"
    expired_mtime = time.time() - 10 * 86400
    os.utime(old_run_dir, (expired_mtime, expired_mtime))

    eng, db = _create_sqlite_session()
    try:
        sv = SourceVideo(url="https://t.co/cleanup-err")
        sc = Script(source_video=sv, script_text="ok")
        asset = Asset(script=sc, asset_type="final_video", file_path=str(old_file))
        db.add_all([sv, sc, asset])
        db.commit()

        rollback_called = False
        orig_commit = db.commit
        orig_rollback = db.rollback

        def failing_commit():
            raise RuntimeError("simulated db failure")

        def spy_rollback():
            nonlocal rollback_called
            rollback_called = True
            return orig_rollback()

        monkeypatch.setattr(db, "commit", failing_commit)
        monkeypatch.setattr(db, "rollback", spy_rollback)

        removed = sm.cleanup_old_runs(days_retention=7, db=db)
        assert removed == 1
        assert not old_run_dir.exists()
        assert rollback_called is True

        # Restore working commit and reconcile idempotently on next run
        monkeypatch.setattr(db, "commit", orig_commit)
        removed_second = sm.cleanup_old_runs(days_retention=7, db=db)
        assert removed_second == 0
        db.refresh(asset)
        assert asset.status == "purged"
        assert asset.purged_at is not None
    finally:
        db.close()
        eng.dispose()
