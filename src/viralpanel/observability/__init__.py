"""Observabilidade do ViralPanel: saúde, fila, falhas e retry.

O módulo só *lê* o sistema. Quem age continua sendo quem já age hoje
(tasks do Celery e ``PublishingService``). Regras:

- Cada probe responde por uma dependência (fail-closed, timeout curto):
  se uma fonte cair, as outras continuam respondendo.
- O service agrega os sinais; a rota só traduz HTTP.
- Nenhuma resposta existente muda de formato: o total das listas vai no
  header ``X-Total-Count`` (ver ``pagination.py``).
"""

from viralpanel.observability.service import ObservabilityService

__all__ = ["ObservabilityService"]
