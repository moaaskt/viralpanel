import json
import socket
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

from viralpanel.config import get_settings
from viralpanel.publishing.base import BasePublisher, PublicationResult
from viralpanel.publishing.metadata import PostMetadata


def _is_timeout_error(exc: BaseException) -> bool:
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return True
    if isinstance(exc, urllib.error.URLError) and isinstance(
        exc.reason, (TimeoutError, socket.timeout)
    ):
        return True
    return False


def _sanitize_error_message(exc: BaseException, secrets: list[str | None]) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        body_snippet = ""
        try:
            raw = exc.read()
            if raw:
                body_snippet = raw.decode("utf-8", errors="replace")[:300]
        except Exception:
            body_snippet = ""
        msg = f"HTTP {exc.code}: {exc.reason}"
        if body_snippet:
            msg = f"{msg} - {body_snippet}"
    else:
        msg = str(exc) or exc.__class__.__name__

    for secret in secrets:
        if secret:
            msg = msg.replace(secret, "[REDACTED]")
            encoded = urllib.parse.quote(secret, safe="")
            if encoded:
                msg = msg.replace(encoded, "[REDACTED]")
    return msg


class FacebookPublisher(BasePublisher):
    """Publicador oficial para Facebook Pages Reels via Meta Graph API v27.0 (video_reels)."""

    platform_name: str = "facebook"
    GRAPH_API_BASE = "https://graph.facebook.com/v27.0"

    def __init__(
        self,
        access_token: str | None = None,
        page_id: str | None = None,
        timeout: int = 60,
    ):
        settings = get_settings()
        self.access_token = (
            access_token
            if access_token is not None
            else settings.facebook_page_access_token
        )
        self.page_id = (
            page_id if page_id is not None else settings.facebook_page_id
        )
        self.timeout = timeout

    def _start_reel_upload(self) -> tuple[str, str]:
        start_url = f"{self.GRAPH_API_BASE}/{self.page_id}/video_reels"
        start_params = {
            "upload_phase": "start",
            "access_token": str(self.access_token),
        }
        req = urllib.request.Request(
            start_url,
            data=urllib.parse.urlencode(start_params).encode("utf-8"),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            raw = resp.read().decode("utf-8")
        data = json.loads(raw) if raw else {}
        if not isinstance(data, dict):
            raise ValueError(
                "Resposta inválida da Meta ao iniciar upload de Facebook Reel."
            )

        video_id = data.get("video_id")
        upload_url = data.get("upload_url")
        if not video_id or not isinstance(video_id, str):
            raise ValueError(
                "Resposta incompleta da Meta em video_reels (start): video_id ausente."
            )
        if not upload_url or not isinstance(upload_url, str):
            raise ValueError(
                "Resposta incompleta da Meta em video_reels (start): upload_url ausente."
            )

        return video_id, upload_url

    def _upload_binary(self, upload_url: str, video_bytes: bytes) -> None:
        file_size = len(video_bytes)
        if file_size <= 0:
            raise ValueError("Arquivo de vídeo vazio para upload no Facebook Reels.")

        req = urllib.request.Request(
            upload_url,
            data=video_bytes,
            headers={
                "Authorization": f"OAuth {self.access_token}",
                "offset": "0",
                "file_size": str(file_size),
                "Content-Type": "application/octet-stream",
                "Content-Length": str(file_size),
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            raw = resp.read().decode("utf-8")

        upload_data = json.loads(raw) if raw else {}
        if not isinstance(upload_data, dict):
            raise ValueError(
                "Resposta inválida da Meta no upload binário do Facebook Reel."
            )

        debug_info = upload_data.get("debug_info")
        if (
            isinstance(debug_info, dict)
            and debug_info.get("type") == "ProcessingFailedError"
        ):
            raise RuntimeError(
                f"Falha no upload binário do Facebook Reel: {debug_info.get('message') or 'ProcessingFailedError'}"
            )

        if upload_data.get("success") is not True:
            raise ValueError(
                "Upload binário do Facebook Reel não retornou success=true."
            )

    def _finish_reel_upload(
        self,
        video_id: str,
        description: str,
        scheduled_for: datetime | None = None,
    ) -> dict:
        finish_url = f"{self.GRAPH_API_BASE}/{self.page_id}/video_reels"
        finish_params: dict[str, str | int] = {
            "upload_phase": "finish",
            "video_id": video_id,
            "video_state": "SCHEDULED" if scheduled_for else "PUBLISHED",
            "description": description[:2200],
            "access_token": str(self.access_token),
        }
        if scheduled_for:
            finish_params["scheduled_publish_time"] = int(scheduled_for.timestamp())

        req = urllib.request.Request(
            finish_url,
            data=urllib.parse.urlencode(finish_params).encode("utf-8"),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            raw = resp.read().decode("utf-8")

        finish_data = json.loads(raw) if raw else {}
        if not isinstance(finish_data, dict):
            raise ValueError(
                "Resposta inválida da Meta em video_reels (finish)."
            )
        if finish_data.get("success") is False:
            raise RuntimeError(
                "Meta Graph API retornou success=false em video_reels (finish)."
            )
        if not (
            finish_data.get("success") is True
            or finish_data.get("video_id")
            or finish_data.get("post_id")
        ):
            raise ValueError(
                "Resposta incompleta da Meta em video_reels (finish)."
            )
        return finish_data

    def _fetch_permalink_url(self, video_id: str) -> str:
        fallback_url = f"https://www.facebook.com/reel/{video_id}"
        query = urllib.parse.urlencode(
            {
                "fields": "permalink_url,status",
                "access_token": str(self.access_token),
            }
        )
        status_url = f"{self.GRAPH_API_BASE}/{video_id}?{query}"
        req = urllib.request.Request(status_url, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
            data = json.loads(raw) if raw else {}
        except Exception:
            return fallback_url

        if not isinstance(data, dict):
            return fallback_url

        status_obj = data.get("status")
        if isinstance(status_obj, dict):
            video_status = str(status_obj.get("video_status") or "").lower()
            if video_status == "error":
                raise RuntimeError(
                    "Processamento do Facebook Reel falhou com video_status=error."
                )

        permalink = data.get("permalink_url")
        if isinstance(permalink, str) and permalink.strip():
            permalink = permalink.strip()
            if permalink.startswith("/"):
                return f"https://www.facebook.com{permalink}"
            return permalink

        return fallback_url

    def publish(
        self,
        video_path: Path,
        metadata: PostMetadata,
        scheduled_for: datetime | None = None,
    ) -> PublicationResult:
        if not self.access_token or not self.page_id:
            return PublicationResult(
                success=False,
                platform=self.platform_name,
                status="failed",
                error_message="FACEBOOK_PAGE_ID ou FACEBOOK_PAGE_ACCESS_TOKEN não configurados",
                scheduled_for=scheduled_for,
            )

        video_file = Path(video_path)
        if not video_file.exists():
            return PublicationResult(
                success=False,
                platform=self.platform_name,
                status="failed",
                error_message=f"Arquivo de vídeo não encontrado: {video_file}",
                scheduled_for=scheduled_for,
            )

        video_id: str | None = None
        uncertain_remote_state = False

        try:
            video_bytes = video_file.read_bytes()
            if not video_bytes:
                raise ValueError(
                    "Arquivo de vídeo vazio para upload no Facebook Reels."
                )

            video_id, upload_url = self._start_reel_upload()

            uncertain_remote_state = True
            self._upload_binary(upload_url=upload_url, video_bytes=video_bytes)

            description = metadata.formatted_caption or metadata.description or metadata.title
            finish_data = self._finish_reel_upload(
                video_id=video_id,
                description=description,
                scheduled_for=scheduled_for,
            )

            external_id = str(finish_data.get("video_id") or video_id)
            permalink = finish_data.get("permalink_url")
            if isinstance(permalink, str) and permalink.strip():
                resolved_url = permalink.strip()
                if resolved_url.startswith("/"):
                    resolved_url = f"https://www.facebook.com{resolved_url}"
            else:
                resolved_url = self._fetch_permalink_url(external_id)

            status = "scheduled" if scheduled_for else "published"
            return PublicationResult(
                success=True,
                platform=self.platform_name,
                publication_id=external_id,
                url=resolved_url,
                status=status,
                scheduled_for=scheduled_for,
            )
        except Exception as exc:
            sanitized = _sanitize_error_message(exc, [self.access_token])
            result_status = (
                "pending_reconciliation"
                if uncertain_remote_state and _is_timeout_error(exc)
                else "failed"
            )
            return PublicationResult(
                success=False,
                platform=self.platform_name,
                publication_id=video_id,
                status=result_status,
                error_message=sanitized,
                scheduled_for=scheduled_for,
            )
