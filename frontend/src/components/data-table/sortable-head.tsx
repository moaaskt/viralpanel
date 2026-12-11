import { ArrowDown, ArrowUp, ArrowUpDown } from 'lucide-react'
import { TableHead } from '@/components/ui/table'
import { cn } from '@/lib/utils'

type SortableHeadProps = {
  label: string
  sortKey: string
  currentSortBy?: string
  currentSortDir?: 'asc' | 'desc'
  onSort: (sortKey: string) => void
  className?: string
}

/**
 * Cabeçalho clicável de coluna ordenável (ordenação no servidor):
 * seta indica a direção atual; clique alterna crescente/decrescente.
 * Mesmo estilo dos TableHead das páginas existentes.
 */
export function SortableHead({
  label,
  sortKey,
  currentSortBy,
  currentSortDir,
  onSort,
  className,
}: SortableHeadProps) {
  const active = currentSortBy === sortKey
  const Icon = active
    ? currentSortDir === 'asc'
      ? ArrowUp
      : ArrowDown
    : ArrowUpDown

  return (
    <TableHead className={cn('text-xs font-bold text-foreground py-2.5', className)}>
      <button
        type='button'
        onClick={() => onSort(sortKey)}
        className='inline-flex items-center gap-1 hover:text-foreground focus-visible:outline-none'
        title={`Ordenar por ${label.toLowerCase()}`}
      >
        {label}
        <Icon
          className={cn(
            'size-3',
            active ? 'text-foreground' : 'text-muted-foreground'
          )}
        />
      </button>
    </TableHead>
  )
}
