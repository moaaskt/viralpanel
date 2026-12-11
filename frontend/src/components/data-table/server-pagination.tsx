import { ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight } from 'lucide-react'
import { getPageNumbers } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'

type ServerPaginationProps = {
  page: number
  pageSize: number
  total: number
  onPageChange: (page: number) => void
  onPageSizeChange: (pageSize: number) => void
}

/**
 * Rodapé de paginação para listas do servidor (mesmo padrão em todas
 * as tabelas do painel): "Mostrando 1–20 de 137", seletor de itens por
 * página e botões de página. O total vem do header X-Total-Count.
 */
export function ServerPagination({
  page,
  pageSize,
  total,
  onPageChange,
  onPageSizeChange,
}: ServerPaginationProps) {
  const totalPages = Math.max(1, Math.ceil(total / pageSize))
  const start = total === 0 ? 0 : (page - 1) * pageSize + 1
  const end = Math.min(page * pageSize, total)
  const pageNumbers = getPageNumbers(page, totalPages)

  return (
    <div className='flex flex-col gap-3 border-t border-border/60 px-5 py-3.5 sm:flex-row sm:items-center sm:justify-between'>
      <p className='text-xs text-muted-foreground'>
        Mostrando {start}–{end} de {total}
      </p>

      <div className='flex items-center gap-2'>
        <Select
          value={`${pageSize}`}
          onValueChange={(value) => onPageSizeChange(Number(value))}
        >
          <SelectTrigger className='h-8 w-17.5'>
            <SelectValue />
          </SelectTrigger>
          <SelectContent side='top'>
            {[10, 20, 50].map((size) => (
              <SelectItem key={size} value={`${size}`}>
                {size}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <span className='hidden text-xs text-muted-foreground sm:block'>
          por página
        </span>
      </div>

      <div className='flex items-center gap-1'>
        <Button
          variant='outline'
          size='sm'
          className='h-8 w-8 p-0'
          onClick={() => onPageChange(1)}
          disabled={page <= 1}
          title='Primeira página'
        >
          <ChevronsLeft className='size-4' />
        </Button>
        <Button
          variant='outline'
          size='sm'
          className='h-8 w-8 p-0'
          onClick={() => onPageChange(page - 1)}
          disabled={page <= 1}
          title='Página anterior'
        >
          <ChevronLeft className='size-4' />
        </Button>
        {pageNumbers.map((pageNumber, index) =>
          pageNumber === '...' ? (
            <span key={`dots-${index}`} className='px-1 text-xs text-muted-foreground'>
              ...
            </span>
          ) : (
            <Button
              key={pageNumber}
              variant={page === pageNumber ? 'default' : 'outline'}
              size='sm'
              className='h-8 min-w-8 px-2 text-xs'
              onClick={() => onPageChange(pageNumber as number)}
            >
              {pageNumber}
            </Button>
          )
        )}
        <Button
          variant='outline'
          size='sm'
          className='h-8 w-8 p-0'
          onClick={() => onPageChange(page + 1)}
          disabled={page >= totalPages}
          title='Próxima página'
        >
          <ChevronRight className='size-4' />
        </Button>
        <Button
          variant='outline'
          size='sm'
          className='h-8 w-8 p-0'
          onClick={() => onPageChange(totalPages)}
          disabled={page >= totalPages}
          title='Última página'
        >
          <ChevronsRight className='size-4' />
        </Button>
      </div>
    </div>
  )
}
