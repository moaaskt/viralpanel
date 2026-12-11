"""Probes de observabilidade: uma classe por fonte de sinal.

Cada probe responde por uma dependência e é fail-closed: se a fonte não
responder dentro do timeout, o probe devolve ``down`` com o motivo, sem
levantar exceção e sem travar quem chamou. O service agrega; os testes
injetam probes falsos no lugar, sem subir infraestrutura.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import time
from dataclasses import dataclass, field
from datetime import datetime, time as dtime, timedelta, timezone
from typing import Protocol

import redis
from sqlalchemy import select
from sqlalchemy.orm import Session

from viralpanel.models import PipelineRun

#: Timeout padrão dos probes (o mesmo padrão do cliente Redis atual).
PROBE_TIMEOUT_SECONDS = 1.0

#: Timeout das chamadas de detalhe do Celery (ping + active + reserved +
#: scheduled). Menor que o de liveness para a página da fila não esperar
#: vários timeouts cheios quando o worker está fora do ar.
SNAPSHOT_TIMEOUT_SECONDS = 0.5

#: Uso de disco a partir do qual o storage vira degradado / fora do ar.
STORAGE_DEGRADED_PERCENT = 80.0
STORAGE_DOWN_PERCENT = 90.0

#: Horas sem execução da esteira até o Beat virar degradado (cadência
#: diária + margem).
BEAT_STALE_HOURS = 26


@dataclass(frozen=True)
class ProbeResult:
    """Resultado de um probe: status, latência e motivo legível."""

    name: str
    status: str  # "ok" | "degraded" | "down"
    latency_ms: float | None
    detail: str


class Probe(Protocol):
    """Interface que todo probe implementa."""

    name: str

    def check(self) -> ProbeResult: ...


def _timed(fn):
    """Executa ``fn`` medindo a latência; erro vira ``down``."""

    def wrapper(self):
        started = time.monotonic()
        try:
            result = fn(self)
        except Exception as exc:  # noqa: BLE001 - probe nunca pode explodir
            return ProbeResult(
                name=self.name,
                status="down",
                latency_ms=(time.monotonic() - started) * 1000,
                detail=f"{exc.__class__.__name__}: {exc}",
            )
        if isinstance(result, ProbeResult):
            return result
        latency_ms = (time.monotonic() - started) * 1000
        status, detail = result
        return ProbeResult(
            name=self.name, status=status, latency_ms=latency_ms, detail=detail
        )

    return wrapper


class DatabaseProbe:
    """SELECT 1 no banco da sessão da requisição."""

    name = "postgresql"

    def __init__(self, db: Session):
        self._db = db

    @_timed
    def check(self) -> ProbeResult:
        self._db.execute(select(1)).scalar()
        return ("ok", "conectado")


class RedisProbe:
    """PING no Redis."""

    name = "redis"

    def __init__(self, client: redis.Redis):
        self._client = client

    @_timed
    def check(self) -> ProbeResult:
        self._client.ping()
        return ("ok", "conectado")


@dataclass
class CelerySnapshot:
    """Retrato da fila/worker num instante (best-effort, pode ser vazio)."""

    workers: list[str] = field(default_factory=list)
    active: list[dict] = field(default_factory=list)
    reserved: list[dict] = field(default_factory=list)
    scheduled: list[dict] = field(default_factory=list)
    queued_messages: list[dict] = field(default_factory=list)

    @property
    def worker_count(self) -> int:
        return len(self.workers)


def _args_summary(args, kwargs) -> str:
    text = ""
    if args:
        text = ", ".join(str(a) for a in args)
    if kwargs:
        kv = ", ".join(f"{k}={v}" for k, v in kwargs.items())
        text = f"{text}, {kv}" if text else kv
    return text[:200] if text else "-"


def _normalize_inspect_task(entry: dict, worker: str, state: str) -> dict:
    request = entry.get("request") or entry
    time_start = entry.get("time_start")
    waiting = None
    if isinstance(time_start, (int, float)):
        waiting = max(0.0, time.time() - float(time_start))
    return {
        "id": str(request.get("id") or entry.get("id") or "?"),
        "name": str(request.get("name") or entry.get("name") or entry.get("type") or "?"),
        "state": state,
        "worker": worker,
        "args_summary": _args_summary(request.get("args"), request.get("kwargs")),
        "waiting_seconds": waiting,
        "eta": entry.get("eta"),
    }


def _decode_queued_message(raw: bytes) -> dict | None:
    """Decodifica uma mensagem do broker (best-effort; None se ilegível)."""
    try:
        envelope = json.loads(raw.decode("utf-8"))
        headers = envelope.get("headers") or {}
        body_raw = envelope.get("body") or ""
        args = kwargs = None
        try:
            body = json.loads(base64.b64decode(body_raw).decode("utf-8"))
            if isinstance(body, (list, tuple)) and len(body) >= 2:
                args, kwargs = body[0], body[1]
        except Exception:  # noqa: BLE001 - corpo ilegível não trava a fila
            pass
        return {
            "id": str(headers.get("id") or "?"),
            "name": str(headers.get("task") or "?"),
            "state": "queued",
            "worker": None,
            "args_summary": _args_summary(args, kwargs)
            or str(headers.get("argsrepr") or "")[:200]
            or "-",
            "waiting_seconds": None,
            "eta": headers.get("eta"),
        }
    except Exception:  # noqa: BLE001 - mensagem ilegível não trava a fila
        return None


class CeleryInspector:
    """Lê workers e tarefas via ``control.inspect`` (somente leitura).

    Nenhuma ação destrutiva: não purga fila nem cancela tarefa.
    """

    def __init__(self, celery_app, *, timeout: float = PROBE_TIMEOUT_SECONDS,
                 snapshot_timeout: float = SNAPSHOT_TIMEOUT_SECONDS):
        self._app = celery_app
        self._timeout = timeout
        self._snapshot_timeout = snapshot_timeout

    def _inspect(self, timeout: float):
        return self._app.control.inspect(timeout=timeout)

    def ping(self) -> list[str]:
        """Workers que responderam ao ping (vazio = nenhum vivo)."""
        try:
            replies = self._inspect(self._timeout).ping() or {}
        except Exception:  # noqa: BLE001 - broker fora vira "sem workers"
            return []
        return sorted(str(w) for w in replies)

    def active_queues(self) -> dict[str, list[str]]:
        """Filas que cada worker consome ({worker: [fila, ...]})."""
        try:
            replies = self._inspect(self._snapshot_timeout).active_queues() or {}
        except Exception:  # noqa: BLE001 - broker fora vira mapa vazio
            return {}
        result: dict[str, list[str]] = {}
        for worker, queues in replies.items():
            result[str(worker)] = [
                str(q.get("name")) for q in (queues or []) if q.get("name")
            ]
        return result

    def snapshot(self) -> CelerySnapshot:
        """Workers + tarefas ativas, reservadas e agendadas."""
        snapshot = CelerySnapshot()
        try:
            insp = self._inspect(self._snapshot_timeout)
            ping = insp.ping() or {}
        except Exception:  # noqa: BLE001 - broker fora vira snapshot vazio
            return snapshot
        if not ping:
            return snapshot
        snapshot.workers = sorted(str(w) for w in ping)

        def _call(method: str) -> dict:
            try:
                return getattr(insp, method)() or {}
            except Exception:  # noqa: BLE001 - uma chamada falhar não trava as outras
                return {}

        for worker, tasks in _call("active").items():
            for entry in tasks or []:
                snapshot.active.append(
                    _normalize_inspect_task(entry, str(worker), "active")
                )
        for worker, tasks in _call("reserved").items():
            for entry in tasks or []:
                snapshot.reserved.append(
                    _normalize_inspect_task(entry, str(worker), "reserved")
                )
        for worker, tasks in _call("scheduled").items():
            for entry in tasks or []:
                snapshot.scheduled.append(
                    _normalize_inspect_task(entry, str(worker), "scheduled")
                )
        return snapshot


class CeleryProbe:
    """Worker Celery vivo? (ping; sem detalhe de tarefas)."""

    name = "worker"

    def __init__(self, inspector: CeleryInspector):
        self._inspector = inspector

    @_timed
    def check(self) -> ProbeResult:
        workers = self._inspector.ping()
        if workers:
            return ("ok", f"{len(workers)} worker(s): {', '.join(workers)}")
        return ("down", "nenhum worker respondeu ao ping")


class QueueProbe:
    """Comprimento da fila no broker (LLEN — só leitura)."""

    name = "queue"

    def __init__(self, client: redis.Redis, queue_name: str = "celery"):
        self._client = client
        self._queue_name = queue_name

    @property
    def queue_name(self) -> str:
        return self._queue_name

    @_timed
    def check(self) -> ProbeResult:
        depth = int(self._client.llen(self._queue_name))
        return ("ok", f"{depth} tarefa(s) aguardando na fila '{self._queue_name}'")

    def depth(self) -> int | None:
        """Comprimento atual da fila (None se o broker não responder)."""
        try:
            return int(self._client.llen(self._queue_name))
        except Exception:  # noqa: BLE001 - broker fora vira None, não exceção
            return None

    def peek(self, count: int = 50) -> list[dict]:
        """Espia até ``count`` mensagens da fila sem consumi-las (LRANGE)."""
        try:
            raw_items = self._client.lrange(self._queue_name, 0, count - 1)
        except Exception:  # noqa: BLE001 - broker fora vira lista vazia
            return []
        decoded = []
        for raw in raw_items or []:
            item = _decode_queued_message(raw)
            if item is not None:
                decoded.append(item)
        return decoded


class StorageProbe:
    """Disco do diretório de storage + pasta de runs."""

    name = "storage"

    def __init__(self, storage_dir: str):
        self._storage_dir = storage_dir

    @_timed
    def check(self) -> ProbeResult:
        if not os.path.isdir(self._storage_dir):
            return ("down", f"diretório não existe: {self._storage_dir}")
        usage = shutil.disk_usage(self._storage_dir)
        used_percent = usage.used / usage.total * 100 if usage.total else 0.0
        free_gb = usage.free / (1024 ** 3)
        runs_dir = os.path.join(self._storage_dir, "runs")
        runs_count = 0
        if os.path.isdir(runs_dir):
            runs_count = sum(1 for _ in os.scandir(runs_dir))
        detail = (
            f"{used_percent:.1f}% usado ({free_gb:.1f} GB livres); "
            f"pasta runs: {runs_count} item(ns)"
        )
        if used_percent >= STORAGE_DOWN_PERCENT:
            return ("down", detail)
        if used_percent >= STORAGE_DEGRADED_PERCENT:
            return ("degraded", detail)
        return ("ok", detail)


class BeatProbe:
    """Beat (agendador da esteira diária) pela última execução registrada.

    O Beat não responde a ping: o sinal honesto é a última run no banco
    comparada com a cadência diária (01:00). Sem run recente, degradado.
    """

    name = "beat"

    def __init__(self, db: Session, *, timezone_name: str = "America/Sao_Paulo",
                 stale_hours: int = BEAT_STALE_HOURS):
        self._db = db
        self._timezone_name = timezone_name
        self._stale_hours = stale_hours

    def _next_scheduled(self, now: datetime) -> datetime:
        from zoneinfo import ZoneInfo

        tz = ZoneInfo(self._timezone_name)
        today_run = now.astimezone(tz).replace(
            hour=1, minute=0, second=0, microsecond=0
        )
        if today_run <= now.astimezone(tz):
            today_run = today_run + timedelta(days=1)
        return today_run.astimezone(timezone.utc)

    @_timed
    def check(self) -> ProbeResult:
        last = self._db.scalars(
            select(PipelineRun).order_by(PipelineRun.started_at.desc()).limit(1)
        ).first()
        now = datetime.now(timezone.utc)
        next_run = self._next_scheduled(now)
        if last is None:
            return (
                "degraded",
                f"nenhuma execução registrada; próxima agendada: "
                f"{next_run.strftime('%d/%m %H:%M')} UTC",
            )
        # SQLite devolve datetime naive; normaliza para UTC antes de
        # comparar (no PostgreSQL o valor já vem com tz).
        last_at = last.started_at
        if last_at.tzinfo is None:
            last_at = last_at.replace(tzinfo=timezone.utc)
        age_hours = (now - last_at).total_seconds() / 3600
        detail = (
            f"última execução: {last_at.strftime('%d/%m %H:%M')} "
            f"({age_hours:.1f}h atrás); próxima agendada: "
            f"{next_run.strftime('%d/%m %H:%M')} UTC"
        )
        if age_hours > self._stale_hours:
            return ("degraded", detail)
        return ("ok", detail)
