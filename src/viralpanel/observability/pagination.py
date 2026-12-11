"""Padrão único de paginação e ordenação das listas (seção 5 do plano).

Regras do padrão:

- Parâmetros iguais em todos os endpoints de lista: ``page`` (a partir
  de 1), ``page_size`` (1..100; a tela oferece 10, 20 ou 50), ``sort_by``
  e ``sort_dir`` (``asc`` / ``desc``).
- O total de itens vai no header de resposta ``X-Total-Count``. O corpo
  continua sendo a lista — nenhum endpoint existente muda de formato.
- ``sort_by`` aceita só as colunas reais de cada lista (lista fechada
  por endpoint); coluna inválida devolve erro 422 claro, nunca é
  ignorada em silêncio.
- Ordenar por ``status`` agrupa iguais e desempata por data decrescente,
  para a lista não embaralhar a cada atualização.
- Os parâmetros antigos ``limit``/``offset`` continuam aceitos e são
  traduzidos para o padrão novo quando ``page``/``page_size`` não são
  informados.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

#: Tamanhos de página oferecidos pela tela.
PAGE_SIZE_OPTIONS = (10, 20, 50)

#: Tamanho padrão e teto (o mesmo teto do ``limit`` atual).
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100

TOTAL_COUNT_HEADER = "X-Total-Count"


@dataclass(frozen=True)
class ListQuery:
    """Parâmetros de lista já validados e resolvidos."""

    page: int
    page_size: int
    sort_by: str
    sort_dir: str
    order_by: tuple

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def _directed(column, direction: str, *, nulls_last: bool = True):
    """Aplica a direção a uma coluna, com nulos sempre por último."""
    if direction == "asc":
        expr = column.asc()
        return expr.nullsfirst() if not nulls_last else expr.nullslast()
    expr = column.desc()
    return expr.nullslast() if nulls_last else expr.nullsfirst()


def resolve_list_query(
    *,
    page: int | None,
    page_size: int | None,
    sort_by: str | None,
    sort_dir: str,
    limit: int | None,
    offset: int | None,
    allowed_sorts: dict[str, tuple],
    default_sort: str,
) -> ListQuery:
    """Valida e resolve os parâmetros de lista de um endpoint.

    ``allowed_sorts`` mapeia o nome aceito em ``sort_by`` para a tupla
    de expressões de ordenação (a primeira é a coluna principal; as
    demais são desempates, sempre decrescentes).
    """
    # Compatibilidade: limit/offset antigos viram page/page_size.
    if page is None and page_size is None and limit is not None:
        page_size = limit
        page = (offset or 0) // limit + 1

    page = page if page is not None else 1
    page_size = page_size if page_size is not None else DEFAULT_PAGE_SIZE
    sort_by = sort_by if sort_by is not None else default_sort
    sort_dir = (sort_dir or "desc").lower()

    if page < 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="page deve ser maior ou igual a 1.",
        )
    if page_size < 1 or page_size > MAX_PAGE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"page_size deve estar entre 1 e {MAX_PAGE_SIZE}.",
        )
    if sort_dir not in ("asc", "desc"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="sort_dir deve ser 'asc' ou 'desc'.",
        )
    if sort_by not in allowed_sorts:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"sort_by inválido: '{sort_by}'. "
                f"Valores aceitos: {', '.join(sorted(allowed_sorts))}."
            ),
        )

    columns = allowed_sorts[sort_by]
    # Tupla vazia = a ordenação é aplicada pelo chamador (ex.: mesclagem
    # em memória); só validamos o nome e a direção.
    order_by = (
        (_directed(columns[0], sort_dir),) + tuple(columns[1:])
        if columns
        else ()
    )
    return ListQuery(
        page=page,
        page_size=page_size,
        sort_by=sort_by,
        sort_dir=sort_dir,
        order_by=order_by,
    )


def apply_list_query(
    db: Session, stmt, list_query: ListQuery
) -> tuple[list, int]:
    """Executa uma lista paginada: devolve (linhas da página, total)."""
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(
        db.scalars(
            stmt.order_by(*list_query.order_by)
            .offset(list_query.offset)
            .limit(list_query.page_size)
        ).all()
    )
    return rows, total


def list_query_params(
    *,
    page: int | None = None,
    page_size: int | None = None,
    sort_by: str | None = None,
    sort_dir: str = "desc",
    limit: int | None = None,
    offset: int | None = None,
    allowed_sorts: dict[str, tuple],
    default_sort: str,
) -> ListQuery:
    """Atalho para uso direto nos endpoints (mesma regra, menos ruído)."""
    return resolve_list_query(
        page=page,
        page_size=page_size,
        sort_by=sort_by,
        sort_dir=sort_dir,
        limit=limit,
        offset=offset,
        allowed_sorts=allowed_sorts,
        default_sort=default_sort,
    )
