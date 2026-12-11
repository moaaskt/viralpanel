import { createFileRoute } from '@tanstack/react-router'
import { PublicationsPage } from '@/features/publications'
import { validateListSearch } from '@/hooks/use-list-search'

export const Route = createFileRoute('/_authenticated/publications/')({
  component: PublicationsPage,
  validateSearch: validateListSearch,
})

