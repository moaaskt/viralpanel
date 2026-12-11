import json
import socket
import time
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


class InstagramPublisher(BasePublisher):
    """Publicador oficial para Instagram Reels via Meta Graph API v21.0 (resumable upload)."""

    platform_name: str = "instagram"
    GRAPH_API_BASE = "https://graph.facebook.com/v21.0"

    def __init__(
        self,
        access_token: str | None = None,
        account_id: str | None = None,
        timeout: int = 60,
        max_poll_attempts: int = 15,
        poll_interval: float = 1.0,
    ):
        if max_poll_attempts < 1:
            raise ValueError("max_poll_attempts deve ser >= 1.")

        settings = get_settings()
        self.access_token = (
            access_token if access_token is not None else settings.instagram_access_token
        )
        self.account_id = (
            account_id if account_id is not None else settings.instagram_account_id
        )
        self.timeout = timeout
        self.max_poll_attempts = max_poll_attempts
        self.poll_interval = poll_interval

    def _create_resumable_container(
        self,
        caption: str,
        scheduled_for: datetime | None = None,
    ) -> tuple[str, str]:
        container_url = f"{self.GRAPH_API_BASE}/{self.account_id}/media"
        container_params: dict[str, str | int] = {
            "media_type": "REELS",
            "upload_type": "resumable",
            "caption": caption[:2200],
            "access_token": str(self.access_token),
        }
        if scheduled_for:
            container_params["scheduled_publish_time"] = int(scheduled_for.timestamp())

        data_encoded = urllib.parse.urlencode(container_params).encode("utf-8")
        req = urllib.request.Request(
            container_url,
            data=data_encoded,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            raw = resp.read().decode("utf-8")
        container_data = json.loads(raw) if raw else {}
        if not isinstance(container_data, dict):
            raise ValueError("Resposta inválida da Meta ao criar container resumable.")

        creation_id = container_data.get("id")
        upload_uri = container_data.get("uri")
        if not creation_id or not isinstance(creation_id, str):
            raise ValueError(
                "Resposta incompleta da Meta ao criar container resumable: id ausente."
            )
        if not upload_uri or not isinstance(upload_uri, str):
            raise ValueError(
                "Resposta incompleta da Meta ao criar container resumable: uri ausente."
            )

        return creation_id, upload_uri

    def _upload_resumable_binary(self, upload_uri: str, video_bytes: bytes) -> None:
        file_size = len(video_bytes)
        if file_size <= 0:
            raise ValueError("Arquivo de vídeo vazio para upload no Instagram Reels.")

        req = urllib.request.Request(
            upload_uri,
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
        if raw:
            upload_data = json.loads(raw)
            if isinstance(upload_data, dict):
                debug_info = upload_data.get("debug_info")
                if isinstance(debug_info, dict) and debug_info.get("type") == "ProcessingFailedError":
                    raise RuntimeError(
                        f"Falha no resumable upload da Meta: {debug_info.get('message') or 'ProcessingFailedError'}"
                    )

    def _poll_container_status(self, creation_id: str) -> str:
        query = urllib.parse.urlencode(
            {"fields": "status_code", "access_token": str(self.access_token)}
        )
        status_url = f"{self.GRAPH_API_BASE}/{creation_id}?{query}"

        for attempt in range(self.max_poll_attempts):
            if attempt > 0 and self.poll_interval > 0:
                time.sleep(self.poll_interval)

            req = urllib.request.Request(status_url, method="GET")
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
            status_data = json.loads(raw) if raw else {}
            if not isinstance(status_data, dict) or not status_data.get("status_code"):
                raise ValueError(
                    "Resposta incompleta da Meta ao consultar status_code do container."
                )

            status_code = str(status_data["status_code"])
            if status_code == "FINISHED":
                return status_code
            if status_code in ("ERROR", "EXPIRED"):
                raise RuntimeError(
                    f"Processamento do container Instagram falhou com status_code={status_code}."
                )
            if status_code != "IN_PROGRESS":
                raise RuntimeError(
                    f"status_code inesperado na Meta Graph API: {status_code}."
                )

        raise TimeoutError(
            f"Polling timeout: container {creation_id} permaneceu em IN_PROGRESS após {self.max_poll_attempts} tentativas."
        )

    def _publish_container(self, creation_id: str) -> str:
        publish_url = f"{self.GRAPH_API_BASE}/{self.account_id}/media_publish"
        publish_params = {
            "creation_id": creation_id,
            "access_token": str(self.access_token),
        }
        req_pub = urllib.request.Request(
            publish_url,
            data=urllib.parse.urlencode(publish_params).encode("utf-8"),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urllib.request.urlopen(req_pub, timeout=self.timeout) as resp_pub:
            raw = resp_pub.read().decode("utf-8")
        pub_data = json.loads(raw) if raw else {}
        if not isinstance(pub_data, dict) or not pub_data.get("id"):
            raise ValueError(
                "Resposta incompleta da Meta em media_publish: id ausente."
            )
        return str(pub_data["id"])

    def publish(
        self,
        video_path: Path,
        metadata: PostMetadata,
        scheduled_for: datetime | None = None,
    ) -> PublicationResult:
        if not self.access_token or not self.account_id:
            return PublicationResult(
                success=False,
                platform=self.platform_name,
                status="failed",
                error_message="INSTAGRAM_ACCESS_TOKEN ou INSTAGRAM_ACCOUNT_ID não configurados",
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

        creation_id: str | None = None
        publish_dispatched = False

        try:
            video_bytes = video_file.read_bytes()
            if not video_bytes:
                raise ValueError("Arquivo de vídeo vazio para upload no Instagram Reels.")

            creation_id, upload_uri = self._create_resumable_container(
                caption=metadata.formatted_caption,
                scheduled_for=scheduled_for,
            )
            if scheduled_for:
                # Container agendado: a Meta publica sozinha no horário. A partir
                # daqui um timeout é incerto (o container pode ser publicado).
                publish_dispatched = True
            self._upload_resumable_binary(upload_uri=upload_uri, video_bytes=video_bytes)
            self._poll_container_status(creation_id=creation_id)

            if scheduled_for:
                # NÃO chamar media_publish: publicaria o Reel imediatamente,
                # anulando o agendamento.
                return PublicationResult(
                    success=True,
                    platform=self.platform_name,
                    publication_id=creation_id,
                    url=None,
                    status="scheduled",
                    scheduled_for=scheduled_for,
                )

            publish_dispatched = True
            media_id = self._publish_container(creation_id=creation_id)

            status = "scheduled" if scheduled_for else "published"
            return PublicationResult(
                success=True,
                platform=self.platform_name,
                publication_id=media_id,
                url=f"https://www.instagram.com/reel/{media_id}/",
                status=status,
                scheduled_for=scheduled_for,
            )
        except Exception as exc:
            sanitized = _sanitize_error_message(exc, [self.access_token])
            result_status = (
                "pending_reconciliation"
                if publish_dispatched and _is_timeout_error(exc)
                else "failed"
            )
            return PublicationResult(
                success=False,
                platform=self.platform_name,
                publication_id=creation_id,
                status=result_status,
                error_message=sanitized,
                scheduled_for=scheduled_for,
            )
