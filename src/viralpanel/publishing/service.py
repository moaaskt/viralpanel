import socket
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from viralpanel.config import get_settings
from viralpanel.idempotency import IdempotencyManager
from viralpanel.models import Asset, Publication, Script
from viralpanel.publishing.auth import PlatformCredentials
from viralpanel.publishing.base import BasePublisher, MockPublisher, PublicationResult
from viralpanel.publishing.facebook import FacebookPublisher
from viralpanel.publishing.instagram import InstagramPublisher
from viralpanel.publishing.metadata import MetadataGenerator
from viralpanel.publishing.tiktok import TikTokPublisher
from viralpanel.publishing.youtube import YouTubePublisher
from viralpanel.telegram.notifier import TelegramNotifier

KNOWN_PLATFORMS = frozenset({"tiktok", "instagram", "facebook", "youtube"})
BLOCKING_PUBLICATION_STATUSES = ("published", "pending_reconciliation")
PUBLICATION_LOCK_TTL_SECONDS = 3600


def _normalize_platform_name(platform: str) -> str:
    plat = platform.strip().lower()
    if plat in ("reels", "insta"):
        return "instagram"
    if plat in ("fb", "facebook_pages"):
        return "facebook"
    if plat in ("shorts", "yt"):
        return "youtube"
    return plat


def _is_uncertain_timeout(exc: BaseException) -> bool:
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return True
    if isinstance(exc, urllib.error.URLError) and isinstance(
        exc.reason, (TimeoutError, socket.timeout)
    ):
        return True
    return False


def _get_dialect_name(db: Session) -> str:
    try:
        bind = db.get_bind()
        if bind is not None and getattr(bind, "dialect", None) is not None:
            return str(bind.dialect.name).lower()
    except Exception:
        pass
    bind_attr = getattr(db, "bind", None)
    if bind_attr is not None and getattr(bind_attr, "dialect", None) is not None:
        return str(bind_attr.dialect.name).lower()
    return ""


class PublishingService:
    """Orquestra a publicação multiplataforma (TikTok, Instagram Reels, YouTube Shorts)."""

    def __init__(
        self,
        publishers: dict[str, BasePublisher] | None = None,
        metadata_generator: MetadataGenerator | None = None,
        notifier: TelegramNotifier | None = None,
        locker: IdempotencyManager | None = None,
    ):
        self.metadata_generator = metadata_generator or MetadataGenerator()
        self.notifier = notifier
        self._locker = locker
        self.publishers = (
            publishers if publishers is not None else self._build_default_publishers()
        )

    def _get_locker(self, locker: IdempotencyManager | None = None) -> IdempotencyManager:
        if locker is not None:
            return locker
        if self._locker is None:
            self._locker = IdempotencyManager()
        return self._locker

    def _build_default_publishers(self) -> dict[str, BasePublisher]:
        settings = get_settings()
        creds = PlatformCredentials.from_settings()
        pubs: dict[str, BasePublisher] = {}

        if settings.pipeline_mock_mode:
            pubs["tiktok"] = (
                TikTokPublisher()
                if creds.is_platform_configured("tiktok")
                else MockPublisher("tiktok")
            )
            pubs["instagram"] = (
                InstagramPublisher()
                if creds.is_platform_configured("instagram")
                else MockPublisher("instagram")
            )
            pubs["facebook"] = (
                FacebookPublisher(
                    access_token=creds.facebook_page_access_token,
                    page_id=creds.facebook_page_id,
                )
                if creds.is_platform_configured("facebook")
                else MockPublisher("facebook")
            )
            pubs["youtube"] = (
                YouTubePublisher()
                if creds.is_platform_configured("youtube")
                else MockPublisher("youtube")
            )
            return pubs

        if creds.is_platform_configured("tiktok"):
            pubs["tiktok"] = TikTokPublisher()
        if creds.is_platform_configured("instagram"):
            pubs["instagram"] = InstagramPublisher()
        if creds.is_platform_configured("facebook"):
            pubs["facebook"] = FacebookPublisher(
                access_token=creds.facebook_page_access_token,
                page_id=creds.facebook_page_id,
            )
        if creds.is_platform_configured("youtube"):
            pubs["youtube"] = YouTubePublisher()

        if not pubs:
            raise ValueError(
                "At least one publishing platform must be configured when PIPELINE_MOCK_MODE=false"
            )

        return pubs

    def _resolve_target_platforms(self, platforms: list[str] | None) -> list[str]:
        if platforms is None:
            return list(self.publishers.keys())

        resolved: list[str] = []
        seen: set[str] = set()
        for raw in platforms:
            if not isinstance(raw, str) or not raw.strip():
                raise ValueError(f"Nome de plataforma inválido: {raw!r}")
            plat = _normalize_platform_name(raw)
            if plat not in self.publishers and plat not in KNOWN_PLATFORMS:
                raise ValueError(f"Plataforma desconhecida: {plat}")
            if plat in self.publishers and plat not in seen:
                seen.add(plat)
                resolved.append(plat)
        return resolved

    def publish_asset(
        self,
        db: Session,
        asset: Asset,
        script: Script,
        scheduled_for: datetime | None = None,
        platforms: list[str] | None = None,
        locker: IdempotencyManager | None = None,
    ) -> list[Publication]:
        if asset is None or script is None:
            raise ValueError("Asset e Script são obrigatórios para publicação.")

        target_platforms = self._resolve_target_platforms(platforms)
        if not target_platforms:
            return []

        active_locker = self._get_locker(locker)
        dialect_name = _get_dialect_name(db)
        video_path = Path(asset.file_path)
        persisted_publications: list[Publication] = []
        published_links: list[str] = []

        for platform in target_platforms:
            publisher = self.publishers[platform]
            lock_key = f"pub:{asset.id}:{platform}"
            if not active_locker.acquire_lock(
                lock_key, ttl_seconds=PUBLICATION_LOCK_TTL_SECONDS
            ):
                continue

            try:
                if dialect_name == "postgresql":
                    db.execute(
                        select(Asset).where(Asset.id == asset.id).with_for_update()
                    ).scalar_one_or_none()

                existing_blocking = db.scalars(
                    select(Publication).where(
                        Publication.asset_id == asset.id,
                        Publication.platform == platform,
                        Publication.status.in_(BLOCKING_PUBLICATION_STATUSES),
                    )
                ).first()
                if existing_blocking is not None:
                    continue

                try:
                    metadata = self.metadata_generator.generate(
                        script=script, platform=platform
                    )
                    res = publisher.publish(
                        video_path=video_path,
                        metadata=metadata,
                        scheduled_for=scheduled_for,
                    )
                except Exception as exc:
                    status_on_exc = (
                        "pending_reconciliation"
                        if _is_uncertain_timeout(exc)
                        else "failed"
                    )
                    res = PublicationResult(
                        success=False,
                        platform=platform,
                        status=status_on_exc,
                        error_message=str(exc) or exc.__class__.__name__,
                        scheduled_for=scheduled_for,
                    )

                if res.status == "pending_reconciliation":
                    final_status = "pending_reconciliation"
                elif not res.success:
                    final_status = "failed"
                else:
                    final_status = res.status

                now_utc = datetime.now(timezone.utc)
                pub_record = Publication(
                    asset_id=asset.id,
                    platform=platform,
                    scheduled_for=scheduled_for,
                    published_at=now_utc if final_status == "published" else None,
                    url=res.url,
                    status=final_status,
                )
                try:
                    db.add(pub_record)
                    db.commit()
                    db.refresh(pub_record)
                except Exception:
                    db.rollback()
                    raise

                persisted_publications.append(pub_record)
                if res.success and res.url and final_status in ("published", "scheduled"):
                    published_links.append(f"{platform.capitalize()}: {res.url}")
            finally:
                active_locker.release_lock(lock_key)

        if self.notifier and published_links:
            links_text = "\n".join(f"• {link}" for link in published_links)
            msg = (
                f"🎉 <b>Vídeo Publicado com Sucesso!</b>\n\n"
                f"{links_text}"
            )
            self.notifier.client.send_message(text=msg)

        return persisted_publications
