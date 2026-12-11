"""Schemas da API de observabilidade (somente leitura + retry)."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict

from viralpanel.api.schemas import PipelineRunSchema


class ComponentHealthSchema(BaseModel):
    """Saúde de um componente (API, banco, Redis, worker, Beat, disco)."""

    name: str  # "api" | "postgresql" | "redis" | "worker" | "beat" | "storage"
    label: str
    status: str  # "ok" | "degraded" | "down"
    latency_ms: Optional[float] = None
    detail: str


class QueueSummarySchema(BaseModel):
    """Contadores da fila num instante."""

    queued: int
    active: int
    reserved: int
    scheduled: int
    workers: int


class OverviewSchema(BaseModel):
    """Retrato geral do sistema (alimenta os cartões da aba)."""

    status: str  # "healthy" | "degraded" | "down"
    checked_at: datetime
    components: list[ComponentHealthSchema]
    queue: QueueSummarySchema
    running_runs: int
    failed_runs_24h: int
    last_run: Optional[PipelineRunSchema] = None


class QueuedTaskSchema(BaseModel):
    """Uma tarefa na fila / em execução / reservada / agendada."""

    id: str
    name: str
    state: str  # "queued" | "active" | "reserved" | "scheduled"
    worker: Optional[str] = None
    args_summary: Optional[str] = None
    waiting_seconds: Optional[float] = None
    eta: Optional[str] = None


class QueueSchema(BaseModel):
    """Detalhe da fila."""

    queued: int
    active: int
    reserved: int
    scheduled: int
    tasks: list[QueuedTaskSchema]
    checked_at: datetime


class WorkerSchema(BaseModel):
    """Um worker Celery que respondeu."""

    name: str
    status: str  # "online"
    queues: list[str]
    active_tasks: int


class WorkersSchema(BaseModel):
    """Workers que responderam ao Celery."""

    workers: list[WorkerSchema]
    checked_at: datetime


class FailureItemSchema(BaseModel):
    """Uma falha recente: run ou publicação (tabela da aba)."""

    model_config = ConfigDict(from_attributes=True)

    kind: str  # "run" | "publication"
    id: str
    title: str
    stage: Optional[str] = None
    status: str  # "failed"
    occurred_at: datetime
    duration_seconds: Optional[float] = None
    error_message: Optional[str] = None
    platform: Optional[str] = None
    retryable: bool = True


class RetryRunResponse(BaseModel):
    """Resposta do retry de run: a nova execução e a task do Celery."""

    run_id: str
    task_id: str
    retry_of: str
    message: str
