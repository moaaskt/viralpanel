import logging
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from viralpanel.config import get_settings
from viralpanel.models import Asset

logger = logging.getLogger(__name__)


class StorageManager:
    def __init__(self, base_dir: str | Path | None = None):
        self.base_dir = Path(base_dir or get_settings().storage_dir).resolve()

    @property
    def runs_dir(self) -> Path:
        return self.base_dir / "runs"

    def _safe(self, path: Path) -> Path:
        resolved = path.resolve()
        if not resolved.is_relative_to(self.base_dir):
            raise ValueError(f"path escapes storage dir: {path}")
        return resolved

    def get_run_dir(self, run_id: str) -> Path:
        run_dir = self._safe(self.runs_dir / run_id / "assets")
        run_dir.mkdir(parents=True, exist_ok=True)
        return run_dir

    def save_bytes(self, run_id: str, filename: str, data: bytes) -> Path:
        target = self._safe(self.get_run_dir(run_id) / filename)
        target.write_bytes(data)
        return target

    def cleanup_old_runs(self, days_retention: int = 7, db: Session | None = None) -> int:
        removed_dirs: list[Path] = []
        if self.runs_dir.exists():
            cutoff = time.time() - days_retention * 86400
            for d in self.runs_dir.iterdir():
                if d.is_dir() and d.stat().st_mtime < cutoff:
                    safe_dir = self._safe(d)
                    shutil.rmtree(safe_dir)
                    removed_dirs.append(safe_dir)

        if db is not None:
            self._reconcile_purged_assets(db=db, removed_dirs=removed_dirs)

        return len(removed_dirs)

    def _reconcile_purged_assets(self, db: Session, removed_dirs: list[Path]) -> None:
        try:
            assets = db.scalars(
                select(Asset).where(Asset.status.is_distinct_from("purged"))
            ).all()
            now = datetime.now(timezone.utc)
            updated = False

            for asset in assets:
                if not asset.file_path:
                    continue
                path = Path(asset.file_path)
                if not path.is_absolute():
                    continue
                try:
                    resolved = path.resolve()
                except OSError:
                    continue
                if not resolved.is_relative_to(self.base_dir):
                    continue

                in_removed_dir = any(resolved.is_relative_to(rd) for rd in removed_dirs)
                if in_removed_dir or not resolved.exists():
                    asset.status = "purged"
                    asset.purged_at = now
                    updated = True

            if updated:
                db.commit()
        except Exception as exc:
            db.rollback()
            logger.warning("Failed to update purged asset lifecycle in database: %s", exc)
