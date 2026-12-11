export type ListSearchParams = {
  page: number
  page_size: number
  sort_by?: string
  sort_dir: 'asc' | 'desc'
  status?: string
  platform?: string
}

/**
 * Normaliza os parâmetros de lista da URL (usado no `validateSearch`
 * de cada rota): página e tamanho com defaults seguros, resto opcional.
 */
export function validateListSearch(search: Record<string, unknown>): ListSearchParams {
  const page = Number(search.page)
  const pageSize = Number(search.page_size)
  return {
    page: Number.isFinite(page) && page >= 1 ? Math.floor(page) : 1,
    page_size: [10, 20, 50].includes(pageSize) ? pageSize : 20,
    sort_by: typeof search.sort_by === 'string' ? search.sort_by : undefined,
    sort_dir: search.sort_dir === 'asc' ? 'asc' : 'desc',
    status: typeof search.status === 'string' ? search.status : undefined,
    platform: typeof search.platform === 'string' ? search.platform : undefined,
  }
}

/**
 * Ações de lista sobre os parâmetros da URL (página, ordenação e
 * filtros ficam na URL: dá para recarregar, voltar e compartilhar a
 * mesma visão). A atualização usa `replace` para não poluir o histórico.
 *
 * Cada página lê o `search` e o `navigate` com o `from` literal da
 * própria rota (o TanStack Router exige o literal para tipar) e passa
 * os dois para cá. Atenção: os dois `from` NÃO são iguais —
 * `useSearch` quer o ID da rota (ex. '/_authenticated/pipeline/'),
 * `useNavigate` quer o caminho completo (ex. '/pipeline/').
 *
 *   const search = useSearch({ from: '/_authenticated/pipeline/' })
 *   const navigate = useNavigate({ from: '/pipeline/' })
 *   const { goToPage, changePageSize, changeSort, changeFilter } =
 *     useListSearchActions(search, (patch) =>
 *       navigate({ search: (prev) => ({ ...prev, ...patch }), replace: true }),
 *     )
 */
export function useListSearchActions(
  search: ListSearchParams,
  updateSearch: (patch: Partial<ListSearchParams>) => void,
) {
  const goToPage = (page: number) => updateSearch({ page })
  const changePageSize = (pageSize: number) =>
    updateSearch({ page_size: pageSize, page: 1 })
  const changeSort = (sortBy: string, currentSortBy?: string, currentSortDir?: 'asc' | 'desc') =>
    updateSearch({
      sort_by: sortBy,
      sort_dir:
        currentSortBy === sortBy
          ? currentSortDir === 'asc'
            ? 'desc'
            : 'asc'
          : 'desc',
      page: 1,
    })
  const changeFilter = (patch: Partial<ListSearchParams>) =>
    updateSearch({ ...patch, page: 1 })

  return { search, updateSearch, goToPage, changePageSize, changeSort, changeFilter }
}
