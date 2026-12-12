import { createFileRoute } from '@tanstack/react-router'
import { ObservabilityPage } from '@/features/observability'
import { validateListSearch } from '@/hooks/use-list-search'

export const Route = createFileRoute('/_authenticated/observability/')({
  component: ObservabilityPage,
  validateSearch: validateListSearch,
})
