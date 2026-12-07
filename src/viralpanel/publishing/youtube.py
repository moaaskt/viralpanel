import json
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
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


def _resolve_oauth_client_pair(
    client_id: str | None,
    client_secret: str | None,
) -> tuple[str | None, str | None]:
    """Resolve client_id e client_secret aceitando string direta ou JSON OAuth do Google."""
    if client_secret and client_secret.lstrip().startswith("{"):
        try:
            parsed = json.loads(client_secret)
            if isinstance(parsed, dict):
                block = parsed.get("installed") or parsed.get("web") or parsed
                if isinstance(block, dict):
                    resolved_id = client_id or block.get("client_id")
                    resolved_secret = block.get("client_secret") or client_secret
                    return resolved_id, resolved_secret
        except Exception:
            pass
    return client_id, client_secret


class YouTubePublisher(BasePublisher):
    """Publicador oficial para YouTube Shorts via YouTube Data API v3 com OAuth 2.0 refresh."""

    platform_name: str = "youtube"
    TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
    UPLOAD_ENDPOINT = (
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=multipart&part=snippet,status"
    )
    TOKEN_EXPIRY_SKEW_SECONDS = 60.0

    def __init__(
        self,
        access_token: str | None = None,
        refresh_token: str | None = None,
        client_id: str | None = None,
        client_secret: str | None = None,
        timeout: int = 120,
        expires_at: float | None = None,
        clock=None,
    ):
        settings = get_settings()
        raw_client_id = (
            client_id
            if client_id is not None
            else getattr(settings, "youtube_client_id", None)
        )
        raw_client_secret = (
            client_secret
            if client_secret is not None
            else settings.youtube_client_secret
        )
        resolved_id, resolved_secret = _resolve_oauth_client_pair(
            raw_client_id, raw_client_secret
        )

        self.access_token = access_token
        self.expires_at: float | None = expires_at
        self.refresh_token = (
            refresh_token if refresh_token is not None else settings.youtube_refresh_token
        )
        self.client_id = resolved_id
        self.client_secret = resolved_secret
        self.timeout = timeout
        self._clock = clock or time.time

    def _is_cached_token_valid(self) -> bool:
        if not self.access_token:
            return False
        if self.expires_at is None:
            return True
        return float(self._clock()) < (self.expires_at - self.TOKEN_EXPIRY_SKEW_SECONDS)

    def _can_refresh_token(self) -> bool:
        return bool(self.refresh_token and self.client_id and self.client_secret)

    def _refresh_access_token(self) -> str:
        if not self.refresh_token or not self.client_id or not self.client_secret:
            raise ValueError(
                "Credenciais OAuth 2.0 incompletas para refresh no YouTube (client_id, client_secret e refresh_token obrigatórios)."
            )

        form_data = urllib.parse.urlencode(
            {
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "refresh_token": self.refresh_token,
                "grant_type": "refresh_token",
            }
        ).encode("utf-8")

        req = urllib.request.Request(
            self.TOKEN_ENDPOINT,
            data=form_data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            raw = resp.read().decode("utf-8")
        token_data = json.loads(raw) if raw else {}
        if not isinstance(token_data, dict) or not token_data.get("access_token"):
            raise ValueError(
                "Resposta incompleta do Google OAuth2: access_token ausente."
            )

        new_token = str(token_data["access_token"])
        raw_expires_in = token_data.get("expires_in", 3600)
        try:
            expires_in = float(raw_expires_in)
        except (TypeError, ValueError) as exc:
            raise ValueError("Campo expires_in inválido na resposta OAuth2 do Google.") from exc
        if expires_in <= 0:
            raise ValueError("Campo expires_in deve ser positivo na resposta OAuth2 do Google.")

        self.access_token = new_token
        self.expires_at = float(self._clock()) + expires_in
        return new_token

    def _ensure_access_token(self) -> str:
        if self._is_cached_token_valid():
            return str(self.access_token)
        if self.refresh_token:
            return self._refresh_access_token()
        raise ValueError("YOUTUBE_REFRESH_TOKEN ou ACCESS_TOKEN não configurado")

    def _build_multipart_payload(
        self,
        file_bytes: bytes,
        metadata: PostMetadata,
        scheduled_for: datetime | None,
    ) -> tuple[bytes, str]:
        snippet = {
            "title": metadata.title[:100],
            "description": metadata.description,
            "tags": metadata.hashtags,
            "categoryId": "22",
        }
        status_info: dict[str, object] = {
            "privacyStatus": "private" if scheduled_for else "public",
            "selfDeclaredMadeForKids": False,
        }
        if scheduled_for:
            status_info["publishAt"] = scheduled_for.isoformat()

        meta_json = json.dumps({"snippet": snippet, "status": status_info})
        boundary = f"----YTuploaderBoundary{uuid.uuid4().hex}"

        body_parts: list[bytes] = [
            f"--{boundary}\r\n".encode("utf-8"),
            b"Content-Type: application/json; charset=UTF-8\r\n\r\n",
            meta_json.encode("utf-8"),
            b"\r\n",
            f"--{boundary}\r\n".encode("utf-8"),
            b"Content-Type: video/mp4\r\n\r\n",
            file_bytes,
            f"\r\n--{boundary}--\r\n".encode("utf-8"),
        ]
        return b"".join(body_parts), boundary

    def _send_multipart_upload(
        self,
        body: bytes,
        boundary: str,
        token: str,
    ) -> dict:
        req = urllib.request.Request(
            self.UPLOAD_ENDPOINT,
            data=body,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": f"multipart/related; boundary={boundary}",
                "Content-Length": str(len(body)),
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            raw = resp.read().decode("utf-8")
        data = json.loads(raw) if raw else {}
        if not isinstance(data, dict) or not data.get("id"):
            raise ValueError("Resposta incompleta do YouTube upload: id ausente.")
        return data

    def publish(
        self,
        video_path: Path,
        metadata: PostMetadata,
        scheduled_for: datetime | None = None,
    ) -> PublicationResult:
        if not self.access_token and not self.refresh_token:
            return PublicationResult(
                success=False,
                platform=self.platform_name,
                status="failed",
                error_message="YOUTUBE_REFRESH_TOKEN ou ACCESS_TOKEN não configurado",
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

        upload_in_flight = False
        try:
            file_bytes = video_file.read_bytes()
            if not file_bytes:
                raise ValueError("Arquivo de vídeo vazio para upload no YouTube Shorts.")

            token = self._ensure_access_token()
            body, boundary = self._build_multipart_payload(
                file_bytes=file_bytes,
                metadata=metadata,
                scheduled_for=scheduled_for,
            )

            try:
                upload_in_flight = True
                data = self._send_multipart_upload(body=body, boundary=boundary, token=token)
            except urllib.error.HTTPError as http_err:
                upload_in_flight = False
                if http_err.code == 401 and self.refresh_token:
                    fresh_token = self._refresh_access_token()
                    upload_in_flight = True
                    data = self._send_multipart_upload(
                        body=body,
                        boundary=boundary,
                        token=fresh_token,
                    )
                else:
                    raise

            video_id = str(data["id"])
            status = "scheduled" if scheduled_for else "published"
            return PublicationResult(
                success=True,
                platform=self.platform_name,
                publication_id=video_id,
                url=f"https://www.youtube.com/shorts/{video_id}",
                status=status,
                scheduled_for=scheduled_for,
            )
        except Exception as exc:
            sanitized = _sanitize_error_message(
                exc,
                [self.access_token, self.refresh_token, self.client_secret],
            )
            result_status = (
                "pending_reconciliation"
                if upload_in_flight and _is_timeout_error(exc)
                else "failed"
            )
            return PublicationResult(
                success=False,
                platform=self.platform_name,
                status=result_status,
                error_message=sanitized,
                scheduled_for=scheduled_for,
            )
