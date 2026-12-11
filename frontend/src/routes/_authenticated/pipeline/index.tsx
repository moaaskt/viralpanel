import { createFileRoute } from '@tanstack/react-router'
import { PipelinePage } from '@/features/pipeline'
import { validateListSearch } from '@/hooks/use-list-search'

export const Route = createFileRoute('/_authenticated/pipeline/')({
  component: PipelinePage,
  validateSearch: validateListSearch,
})

