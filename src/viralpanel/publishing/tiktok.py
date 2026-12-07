import json
import socket
import time
import urllib.error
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
    return msg


class TikTokPublisher(BasePublisher):
    """Publicador oficial usando TikTok Content Posting API v2 (init + chunked PUT + status poll)."""

    platform_name: str = "tiktok"
    INIT_ENDPOINT = "https://open.tiktokapis.com/v2/post/publish/video/init/"
    STATUS_ENDPOINT = "https://open.tiktokapis.com/v2/post/publish/status/fetch/"

    MIN_CHUNK_SIZE = 5 * 1024 * 1024  # 5 MiB
    MAX_CHUNK_SIZE = 64 * 1024 * 1024  # 64 MiB
    DEFAULT_CHUNK_SIZE = 10 * 1024 * 1024  # 10 MiB

    TERMINAL_SUCCESS_STATUSES = frozenset({"PUBLISH_COMPLETE", "SEND_TO_USER_INBOX"})
    TERMINAL_FAILURE_STATUSES = frozenset({"FAILED"})
    IN_PROGRESS_STATUSES = frozenset(
        {"PROCESSING_UPLOAD", "PROCESSING_DOWNLOAD", "IN_PROGRESS"}
    )

    def __init__(
        self,
        access_token: str | None = None,
        timeout: int = 60,
        chunk_size: int = DEFAULT_CHUNK_SIZE,
        max_poll_attempts: int = 10,
        poll_interval: float = 1.0,
    ):
        if chunk_size < self.MIN_CHUNK_SIZE or chunk_size > self.MAX_CHUNK_SIZE:
            raise ValueError(
                f"chunk_size deve estar entre {self.MIN_CHUNK_SIZE} (5MB) e {self.MAX_CHUNK_SIZE} (64MB)."
            )
        if max_poll_attempts < 1:
            raise ValueError("max_poll_attempts deve ser >= 1.")

        settings = get_settings()
        self.access_token = access_token if access_token is not None else settings.tiktok_access_token
        self.timeout = timeout
        self.chunk_size = chunk_size
        self.max_poll_attempts = max_poll_attempts
        self.poll_interval = poll_interval

    def _plan_chunks(self, video_size: int) -> tuple[int, int, list[tuple[int, int]]]:
        if video_size <= 0:
            raise ValueError("Arquivo de vídeo vazio para upload no TikTok.")

        if video_size < self.MIN_CHUNK_SIZE or video_size <= self.chunk_size:
            return video_size, 1, [(0, video_size - 1)]

        effective_chunk_size = self.chunk_size
        if video_size // effective_chunk_size == 1 and video_size > self.MAX_CHUNK_SIZE:
            effective_chunk_size = max(self.MIN_CHUNK_SIZE, video_size // 2)

        total_chunk_count = video_size // effective_chunk_size
        ranges: list[tuple[int, int]] = []
        for idx in range(total_chunk_count):
            start = idx * effective_chunk_size
            end = (
                video_size - 1
                if idx == total_chunk_count - 1
                else start + effective_chunk_size - 1
            )
            ranges.append((start, end))

        return effective_chunk_size, total_chunk_count, ranges

    def _init_upload(
        self,
        video_size: int,
        chunk_size: int,
        total_chunk_count: int,
        title: str,
    ) -> tuple[str, str]:
        payload = {
            "post_info": {
                "title": title[:2200],
                "privacy_level": "PUBLIC_TO_EVERYONE",
                "disable_duet": False,
                "disable_stitch": False,
                "disable_comment": False,
            },
            "source_info": {
                "source": "FILE_UPLOAD",
                "video_size": video_size,
                "chunk_size": chunk_size,
                "total_chunk_count": total_chunk_count,
            },
        }
        req = urllib.request.Request(
            self.INIT_ENDPOINT,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.access_token}",
                "Content-Type": "application/json; charset=UTF-8",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            raw = resp.read().decode("utf-8")
        body = json.loads(raw) if raw else {}
        if not isinstance(body, dict):
            raise ValueError("Resposta inválida do TikTok init.")

        err = body.get("error")
        if isinstance(err, dict) and err.get("code") not in (None, "", "ok"):
            raise RuntimeError(
                f"Erro TikTok init ({err.get('code')}): {err.get('message') or 'falha na inicialização'}"
            )

        data = body.get("data")
        if not isinstance(data, dict):
            raise ValueError("Resposta incompleta do TikTok init: bloco data ausente.")

        publish_id = data.get("publish_id")
        upload_url = data.get("upload_url")
        if not publish_id or not isinstance(publish_id, str):
            raise ValueError("Resposta incompleta do TikTok init: publish_id ausente.")
        if not upload_url or not isinstance(upload_url, str):
            raise ValueError("Resposta incompleta do TikTok init: upload_url ausente.")

        return publish_id, upload_url

    def _upload_chunks(
        self,
        video_file: Path,
        upload_url: str,
        video_size: int,
        ranges: list[tuple[int, int]],
    ) -> None:
        with video_file.open("rb") as fh:
            for start, end in ranges:
                expected_len = end - start + 1
                fh.seek(start)
                chunk_bytes = fh.read(expected_len)
                chunk_len = len(chunk_bytes)
                if chunk_len != expected_len:
                    raise ValueError(
                        f"Leitura incompleta de chunk do vídeo: esperado {expected_len}, lido {chunk_len}."
                    )

                put_req = urllib.request.Request(
                    upload_url,
                    data=chunk_bytes,
                    headers={
                        "Content-Type": "video/mp4",
                        "Content-Range": f"bytes {start}-{end}/{video_size}",
                        "Content-Length": str(chunk_len),
                    },
                    method="PUT",
                )
                with urllib.request.urlopen(put_req, timeout=self.timeout) as put_resp:
                    put_resp.read()

    def _poll_publish_status(self, publish_id: str) -> dict:
        payload_bytes = json.dumps({"publish_id": publish_id}).encode("utf-8")
        for attempt in range(self.max_poll_attempts):
            if attempt > 0 and self.poll_interval > 0:
                time.sleep(self.poll_interval)

            req = urllib.request.Request(
                self.STATUS_ENDPOINT,
                data=payload_bytes,
                headers={
                    "Authorization": f"Bearer {self.access_token}",
                    "Content-Type": "application/json; charset=UTF-8",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
            body = json.loads(raw) if raw else {}
            if not isinstance(body, dict):
                raise ValueError("Resposta inválida do TikTok status/fetch.")

            err = body.get("error")
            if isinstance(err, dict) and err.get("code") not in (None, "", "ok"):
                raise RuntimeError(
                    f"Erro TikTok status/fetch ({err.get('code')}): {err.get('message') or 'falha na consulta'}"
                )

            data = body.get("data")
            if not isinstance(data, dict) or not data.get("status"):
                raise ValueError("Resposta incompleta do TikTok status/fetch: status ausente.")

            status_val = str(data["status"])
            if status_val in self.TERMINAL_SUCCESS_STATUSES:
                return data
            if status_val in self.TERMINAL_FAILURE_STATUSES:
                fail_reason = data.get("fail_reason") or "motivo não informado"
                raise RuntimeError(
                    f"Publicação no TikTok falhou com status={status_val}: {fail_reason}"
                )
            if status_val not in self.IN_PROGRESS_STATUSES:
                raise RuntimeError(f"Status inesperado no TikTok status/fetch: {status_val}")

        raise TimeoutError(
            f"Timeout ao consultar status de publicação no TikTok após {self.max_poll_attempts} tentativas."
        )

    def publish(
        self,
        video_path: Path,
        metadata: PostMetadata,
        scheduled_for: datetime | None = None,
    ) -> PublicationResult:
        if not self.access_token:
            return PublicationResult(
                success=False,
                platform=self.platform_name,
                status="failed",
                error_message="TIKTOK_ACCESS_TOKEN não configurado",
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

        publish_id: str | None = None
        upload_started = False

        try:
            video_size = video_file.stat().st_size
            planned_chunk_size, total_chunk_count, ranges = self._plan_chunks(video_size)
            publish_id, upload_url = self._init_upload(
                video_size=video_size,
                chunk_size=planned_chunk_size,
                total_chunk_count=total_chunk_count,
                title=metadata.formatted_caption,
            )

            upload_started = True
            self._upload_chunks(
                video_file=video_file,
                upload_url=upload_url,
                video_size=video_size,
                ranges=ranges,
            )
            status_data = self._poll_publish_status(publish_id)

            post_ids = (
                status_data.get("publicaly_available_post_id")
                or status_data.get("publicly_available_post_id")
                or []
            )
            if isinstance(post_ids, list) and post_ids:
                url = f"https://www.tiktok.com/publish/{publish_id}?post_id={post_ids[0]}"
            else:
                url = f"https://www.tiktok.com/publish/{publish_id}"

            status = "scheduled" if scheduled_for else "published"
            return PublicationResult(
                success=True,
                platform=self.platform_name,
                publication_id=publish_id,
                url=url,
                status=status,
                scheduled_for=scheduled_for,
            )
        except Exception as exc:
            sanitized = _sanitize_error_message(exc, [self.access_token])
            result_status = (
                "pending_reconciliation"
                if upload_started and _is_timeout_error(exc)
                else "failed"
            )
            return PublicationResult(
                success=False,
                platform=self.platform_name,
                publication_id=publish_id,
                status=result_status,
                error_message=sanitized,
                scheduled_for=scheduled_for,
            )
