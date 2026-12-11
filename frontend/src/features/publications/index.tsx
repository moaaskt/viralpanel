import { useEffect, useState, useCallback, useRef } from 'react'
import {
  Share2,
  ExternalLink,
  Clock,
  CheckCircle2,
  AlertCircle,
  Calendar,
  Video,
  RefreshCw,
} from 'lucide-react'
import { toast } from 'sonner'
import { ViralHeader } from '@/components/layout/viral-header'
import { Main } from '@/components/layout/main'
import { RetryConfirmDialog } from '@/components/retry-confirm-dialog'
import { useRetryAction } from '@/hooks/use-retry-action'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { ServerPagination } from '@/components/data-table/server-pagination'
import { SortableHead } from '@/components/data-table/sortable-head'
import { useListSearchActions } from '@/hooks/use-list-search'
import { useNavigate, useSearch } from '@tanstack/react-router'
import {
  fetchHealth,
  fetchPublicationsPage,
  type HealthResponse,
  type Publication,
} from '@/services/api'

function InstagramIcon(props: React.SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 24 24" width="24" height="24" stroke="currentColor" strokeWidth="2" fill="none" strokeLinecap="round" strokeLinejoin="round" {...props}>
      <rect width="20" height="20" x="2" y="2" rx="5" ry="5" />
      <path d="M16 11.37A4 4 0 1 1 12.63 8 4 4 0 0 1 16 11.37z" />
      <line x1="17.5" x2="17.51" y1="6.5" y2="6.5" />
    </svg>
  )
}

function YoutubeIcon(props: React.SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 24 24" width="24" height="24" stroke="currentColor" strokeWidth="2" fill="none" strokeLinecap="round" strokeLinejoin="round" {...props}>
      <path d="M2.5 17a24.12 24.12 0 0 1 0-10 2 2 0 0 1 1.4-1.4 49.56 49.56 0 0 1 16.2 0A2 2 0 0 1 21.5 7a24.12 24.12 0 0 1 0 10 2 2 0 0 1-1.4 1.4 49.55 49.55 0 0 1-16.2 0A2 2 0 0 1 2.5 17" />
      <polygon points="10 15 15 12 10 9 10 15" fill="currentColor" />
    </svg>
  )
}

export function PublicationsPage() {
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [publications, setPublications] = useState<Publication[]>([])
  const [publicationsTotal, setPublicationsTotal] = useState(0)
  const [loading, setLoading] = useState(false)
  const hasLoadedRef = useRef(false)
  const search = useSearch({ from: '/_authenticated/publications/' })
  const navigate = useNavigate({ from: '/publications/' })
  const { goToPage, changePageSize, changeSort, changeFilter } =
    useListSearchActions(search, (patch) =>
      navigate({ search: (prev) => ({ ...prev, ...patch }), replace: true }),
    )
  const currentSortBy = search.sort_by ?? 'published_at'
  const currentSortDir = search.sort_dir ?? 'desc'

  const loadHealth = useCallback(async () => {
    try {
      const hData = await fetchHealth()
      setHealth(hData)
    } catch {
      // Health indicator updates independently without blocking primary data
    }
  }, [])

  const loadData = useCallback(async (silent = false) => {
    const showLoading = !silent || !hasLoadedRef.current
    try {
      if (showLoading) setLoading(true)
      const pData = await fetchPublicationsPage({
        page: search.page,
        page_size: search.page_size,
        sort_by: search.sort_by,
        sort_dir: search.sort_dir,
        status: search.status,
        platform: search.platform,
      })
      setPublications(pData.items)
      setPublicationsTotal(pData.total)
      hasLoadedRef.current = true
    } catch (err: unknown) {
      toast.error('Erro ao carregar publicações', {
        description: err instanceof Error ? err.message : undefined,
      })
    } finally {
      if (showLoading) setLoading(false)
    }
  }, [search.page, search.page_size, search.sort_by, search.sort_dir, search.status, search.platform])

  const retry = useRetryAction('publications', () => {
    void loadData(true)
  })

  useEffect(() => {
    let active = true
    void Promise.resolve().then(() => {
      if (!active) return
      void loadData(false)
      void loadHealth()
    })
    return () => {
      active = false
    }
  }, [loadData, loadHealth])

  // Solid, non-neon badge colors
  const getPlatformBadge = (platform: string) => {
    switch (platform.toLowerCase()) {
      case 'tiktok':
        return (
          <span className='inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-bold text-white bg-slate-900 dark:bg-slate-800'>
            <Video className='size-3' />
            TikTok
          </span>
        )
      case 'instagram':
        return (
          <span className='inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-bold text-white bg-fuchsia-800 dark:bg-fuchsia-900'>
            <InstagramIcon className='size-3' />
            Instagram Reels
          </span>
        )
      case 'youtube':
        return (
          <span className='inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-bold text-white bg-red-700 dark:bg-red-800'>
            <YoutubeIcon className='size-3' />
            YouTube Shorts
          </span>
        )
      default:
        return (
          <span className='inline-flex items-center px-2 py-0.5 rounded text-xs font-medium text-slate-800 bg-slate-200 dark:bg-slate-800 dark:text-slate-200'>
            {platform}
          </span>
        )
    }
  }

  const getStatusBadge = (status: string) => {
    switch (status.toLowerCase()) {
      case 'published':
        return (
          <span className='inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-semibold text-white bg-emerald-700 dark:bg-emerald-800'>
            <CheckCircle2 className='size-3' />
            Publicado
          </span>
        )
      case 'scheduled':
        return (
          <span className='inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-semibold text-white bg-blue-700 dark:bg-blue-800'>
            <Clock className='size-3' />
            Agendado
          </span>
        )
      case 'failed':
        return (
          <span className='inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-semibold text-white bg-rose-700 dark:bg-rose-800'>
            <AlertCircle className='size-3' />
            Falha
          </span>
        )
      case 'cancelled':
        return (
          <span className='inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-semibold text-white bg-slate-500 dark:bg-slate-600'>
            <AlertCircle className='size-3' />
            Cancelado
          </span>
        )
      default:
        return (
          <span className='inline-flex items-center px-2 py-0.5 rounded text-xs font-medium text-slate-800 bg-slate-200 dark:bg-slate-800 dark:text-slate-200 capitalize'>
            {status}
          </span>
        )
    }
  }

  return (
    <>
      <ViralHeader
        title='Publicações Oficiais'
        subtitle='Histórico e agendamento de postagens em TikTok, Instagram Reels e YouTube Shorts'
        health={health}
        isLoading={loading}
        onRefresh={() => {
          void loadData(false)
          void loadHealth()
        }}
      />

      <Main className='flex flex-col gap-6 p-4 sm:p-6 lg:p-8 max-w-[1600px] mx-auto w-full'>
        <Card className='rounded-xl border border-border/80 bg-card shadow-xs'>
          <CardHeader className='p-5 pb-3 border-b border-border/60'>
            <div className='flex items-center justify-between gap-3 flex-wrap'>
              <div>
                <CardTitle className='text-sm font-bold uppercase tracking-wider text-foreground'>
                  Histórico de Postagens Oficiais
                </CardTitle>
                <CardDescription className='text-xs mt-0.5'>
                  Vídeos renderizados e transmitidos via endpoints oficiais dos parceiros
                </CardDescription>
              </div>
              <div className='flex items-center gap-2'>
                <Select
                  value={search.platform ?? 'all'}
                  onValueChange={(value) =>
                    changeFilter({ platform: value === 'all' ? undefined : value })
                  }
                >
                  <SelectTrigger className='h-8 w-36 text-xs'>
                    <SelectValue placeholder='Todas as redes' />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value='all'>Todas as redes</SelectItem>
                    <SelectItem value='tiktok'>TikTok</SelectItem>
                    <SelectItem value='instagram'>Instagram</SelectItem>
                    <SelectItem value='youtube'>YouTube</SelectItem>
                    <SelectItem value='facebook'>Facebook</SelectItem>
                  </SelectContent>
                </Select>
                <Select
                  value={search.status ?? 'all'}
                  onValueChange={(value) =>
                    changeFilter({ status: value === 'all' ? undefined : value })
                  }
                >
                  <SelectTrigger className='h-8 w-36 text-xs'>
                    <SelectValue placeholder='Todos os status' />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value='all'>Todos os status</SelectItem>
                    <SelectItem value='published'>Publicado</SelectItem>
                    <SelectItem value='scheduled'>Agendado</SelectItem>
                    <SelectItem value='failed'>Falha</SelectItem>
                    <SelectItem value='cancelled'>Cancelado</SelectItem>
                  </SelectContent>
                </Select>
                <span className='inline-flex items-center px-2 py-0.5 rounded text-xs font-bold text-white bg-slate-900 dark:bg-slate-800'>
                  {publicationsTotal} {publicationsTotal === 1 ? 'publicação' : 'publicações'}
                </span>
              </div>
            </div>
          </CardHeader>
          <CardContent className='p-0'>
            {publications.length === 0 ? (
              <div className='flex flex-col items-center justify-center py-12 text-center text-muted-foreground px-4'>
                <Share2 className='size-10 opacity-30 mb-2' />
                <p className='text-sm font-semibold'>Nenhuma publicação registrada ainda.</p>
                <p className='text-xs mt-0.5'>
                  Após aprovação pelo Telegram, os vídeos renderizados são publicados automaticamente aqui.
                </p>
              </div>
            ) : (
              <div className='overflow-x-auto'>
                <Table>
                  <TableHeader className='bg-muted/25'>
                    <TableRow className='hover:bg-transparent border-b border-border/60'>
                      <SortableHead
                        label='Plataforma'
                        sortKey='platform'
                        currentSortBy={currentSortBy}
                        currentSortDir={currentSortDir}
                        onSort={(key) => changeSort(key, currentSortBy, currentSortDir)}
                        className='pl-5'
                      />
                      <SortableHead
                        label='Status'
                        sortKey='status'
                        currentSortBy={currentSortBy}
                        currentSortDir={currentSortDir}
                        onSort={(key) => changeSort(key, currentSortBy, currentSortDir)}
                      />
                      <TableHead className='text-xs font-bold text-foreground py-2.5'>Tema</TableHead>
                      <TableHead className='text-xs font-bold text-foreground py-2.5'>Gancho</TableHead>
                      <TableHead className='text-xs font-bold text-foreground py-2.5'>Voz / Avatar</TableHead>
                      <TableHead className='text-xs font-bold text-foreground py-2.5'>Agendado Para</TableHead>
                      <SortableHead
                        label='Publicado Em'
                        sortKey='published_at'
                        currentSortBy={currentSortBy}
                        currentSortDir={currentSortDir}
                        onSort={(key) => changeSort(key, currentSortBy, currentSortDir)}
                      />
                      <TableHead className='text-xs font-bold text-foreground py-2.5'>Asset ID</TableHead>
                      <TableHead className='text-xs font-bold text-foreground py-2.5 text-right'>Link Oficial</TableHead>
                      <TableHead className='text-xs font-bold text-foreground py-2.5 pr-5 text-right'>Ações</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {publications.map((pub) => (
                      <TableRow key={pub.id} className='hover:bg-muted/40 transition-colors border-b border-border/40'>
                        <TableCell className='py-3 pl-4'>{getPlatformBadge(pub.platform)}</TableCell>
                        <TableCell className='py-3'>{getStatusBadge(pub.status)}</TableCell>
                        <TableCell className='text-xs text-foreground py-3 max-w-44 truncate' title={pub.title ?? ''}>
                          {pub.title ?? '-'}
                        </TableCell>
                        <TableCell className='text-xs text-muted-foreground py-3 max-w-64 truncate' title={pub.hook ?? ''}>
                          {pub.hook ?? '-'}
                        </TableCell>
                        <TableCell className='text-xs text-muted-foreground py-3 max-w-44 truncate' title={[pub.voice, pub.avatar].filter(Boolean).join(' • ')}>
                          {[pub.voice, pub.avatar].filter(Boolean).join(' • ') || '-'}
                        </TableCell>
                        <TableCell className='text-xs text-muted-foreground whitespace-nowrap py-3'>
                          {pub.scheduled_for ? (
                            <div className='flex items-center gap-1.5'>
                              <Calendar className='size-3 text-muted-foreground' />
                              {new Date(pub.scheduled_for).toLocaleString('pt-BR')}
                            </div>
                          ) : (
                            '-'
                          )}
                        </TableCell>
                        <TableCell className='text-xs text-muted-foreground whitespace-nowrap py-3'>
                          {pub.published_at
                            ? new Date(pub.published_at).toLocaleString('pt-BR')
                            : '-'}
                        </TableCell>
                        <TableCell className='font-mono text-xs text-muted-foreground py-3'>
                          {pub.asset_id.slice(0, 8)}...
                        </TableCell>
                        <TableCell className='py-3 text-right'>
                          {pub.url ? (
                            <Button
                              variant='outline'
                              size='sm'
                              asChild
                              className='h-7 px-2.5 gap-1 text-xs font-semibold border-border shadow-2xs hover:bg-accent'
                            >
                              <a
                                href={pub.url}
                                target='_blank'
                                rel='noopener noreferrer'
                              >
                                <ExternalLink className='size-3 text-foreground' />
                                Ver Post
                              </a>
                            </Button>
                          ) : (
                            <span className='text-xs text-muted-foreground italic'>
                              Aguardando link
                            </span>
                          )}
                        </TableCell>
                        <TableCell className='py-3 pr-5 text-right'>
                          {pub.status === 'failed' ? (
                            <Button
                              variant='outline'
                              size='sm'
                              disabled={retry.retrying}
                              onClick={() =>
                                retry.requestRetry({
                                  kind: 'publication',
                                  id: pub.id,
                                  label: `${pub.platform} · ${pub.title ?? pub.asset_id.slice(0, 8)}`,
                                })
                              }
                              className='h-7 px-2.5 gap-1 text-xs font-semibold border-border shadow-2xs hover:bg-accent'
                            >
                              <RefreshCw className='size-3 shrink-0' />
                              Tentar de novo
                            </Button>
                          ) : (
                            <span className='text-xs text-muted-foreground'>-</span>
                          )}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
            {publicationsTotal > 0 && (
              <ServerPagination
                page={search.page}
                pageSize={search.page_size}
                total={publicationsTotal}
                onPageChange={goToPage}
                onPageSizeChange={changePageSize}
              />
            )}
          </CardContent>
        </Card>
      </Main>

      <RetryConfirmDialog
        target={retry.confirmTarget}
        retrying={retry.retrying}
        onCancel={retry.cancelRetry}
        onConfirm={() => void retry.confirmRetry()}
      />
    </>
  )
}
