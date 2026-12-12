import { createFileRoute } from '@tanstack/react-router'
import { VideosPage } from '@/features/videos'
import { validateListSearch } from '@/hooks/use-list-search'

export const Route = createFileRoute('/_authenticated/videos/')({
  component: VideosPage,
  validateSearch: validateListSearch,
})

