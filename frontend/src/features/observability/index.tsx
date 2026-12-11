import { useEffect, useState, useCallback, useRef } from 'react'
import {
  Activity,
  AlertCircle,
  CheckCircle2,
  Clock,
  Cpu,
  Database,
  Gauge,
  HardDrive,
  Layers,
  RefreshCw,
  Server,
  XCircle,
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
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { ServerPagination } from '@/components/data-table/server-pagination'
import { SortableHead } from '@/components/data-table/sortable-head'
import { useListSearchActions } from '@/hooks/use-list-search'
import { useNavigate, useSearch } from '@tanstack/react-router'
import {
  fetchFailures,
  fetchHealth,
  fetchOverview,
  fetchQueueDetail,
  type FailureItem,
  type HealthResponse,
  type OverviewResponse,
  type QueueResponse,
} from '@/services/api'
import { Button } from '@/components/ui/button'

function UpdatedAgo({ timestamp }: { timestamp: Date | null }) {
  const [, setTick] = useState(0)
  useEffect(() => {
    const id = setInterval(() => setTick((t) => t + 1), 1000)
    return () => clearInterval(id)
  }, [])
  if (!timestamp) return null
  const seconds = Math.max(0, Math.floor((Date.now() - timestamp.getTime()) / 1000))
  return (
    <span className='text-xs text-muted-foreground'>
      atualizado há {seconds}s
    </span>
  )
}

const COMPONENT_ICONS: Record<string, typeof Server> = {
  api: Server,
  postgresql: Database,
  redis: Layers,
  worker: Cpu,
  beat: Clock,
  storage: HardDrive,
}

export function ObservabilityPage() {
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [overview, setOverview] = useState<OverviewResponse | null>(null)
  const [queue, setQueue] = useState<QueueResponse | null>(null)
  const [failures, setFailures] = useState<FailureItem[]>([])
  const [failuresTotal, setFailuresTotal] = useState(0)
  const [loading, setLoading] = useState(false)
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null)
  const hasLoadedRef = useRef(false)
  const search = useSearch({ from: '/_authenticated/observability/' })
  const navigate = useNavigate({ from: '/observability/' })
  const { goToPage, changePageSize, changeSort } = useListSearchActions(
    search,
    (patch) =>
      navigate({ search: (prev) => ({ ...prev, ...patch }), replace: true }),
  )
  const failuresPage = search.page
  const failuresPageSize = search.page_size
  const failuresSortBy = search.sort_by ?? 'occurred_at'
  const failuresSortDir = search.sort_dir ?? 'desc'

  const loadHealth = useCallback(async () => {
    try {
      const hData = await fetchHealth()
      setHealth(hData)
    } catch {
      // Health indicator updates independently without blocking primary data
    }
  }, [])

  const loadOverview = useCallback(async () => {
    try {
      const data = await fetchOverview()
      setOverview(data)
    } catch {
      // A tela mostra o componente como fora do ar; não bloqueia o resto
      setOverview(null)
    }
  }, [])

  const loadQueue = useCallback(async () => {
    try {
      const data = await fetchQueueDetail()
      setQueue(data)
    } catch {
      setQueue(null)
    }
  }, [])

  const loadFailures = useCallback(async () => {
    try {
      const data = await fetchFailures({
        page: failuresPage,
        page_size: failuresPageSize,
        sort_by: failuresSortBy,
        sort_dir: failuresSortDir,
      })
      setFailures(data.items)
      setFailuresTotal(data.total)
    } catch (err: unknown) {
      toast.error('Erro ao carregar falhas recentes', {
        description: err instanceof Error ? err.message : undefined,
      })
    }
  }, [failuresPage, failuresPageSize, failuresSortBy, failuresSortDir])

  const loadData = useCallback(
    async (silent = false) => {
      if (document.hidden) return
      const showLoading = !silent || !hasLoadedRef.current
      try {
        if (showLoading) setLoading(true)
        await Promise.all([loadOverview(), loadQueue(), loadFailures()])
        setLastUpdated(new Date())
        hasLoadedRef.current = true
      } finally {
        if (showLoading) setLoading(false)
      }
    },
    [loadOverview, loadQueue, loadFailures]
  )

  const retry = useRetryAction('observability', () => {
    void loadData(true)
  })

  useEffect(() => {
    let active = true
    void Promise.resolve().then(() => {
      if (!active) return
      void loadData(false)
      void loadHealth()
    })
    const interval = setInterval(() => {
      void loadData(true)
      void loadHealth()
    }, 10000)
    const onVisibility = () => {
      if (!document.hidden) void loadData(true)
    }
    document.addEventListener('visibilitychange', onVisibility)
    return () => {
      active = false
      clearInterval(interval)
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [loadData, loadHealth])

  const handleSortFailures = (key: string) => {
    changeSort(key, failuresSortBy, failuresSortDir)
  }

  // Solid, non-neon badge colors
  const getOverallBadge = (status?: string) => {
    switch (status) {
      case 'healthy':
        return (
          <span className='inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-semibold text-white bg-emerald-700 dark:bg-emerald-800'>
            <CheckCircle2 className='size-3' />
            Saudável
          </span>
        )
      case 'degraded':
        return (
          <span className='inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-semibold text-white bg-amber-700 dark:bg-amber-800'>
            <AlertCircle className='size-3' />
            Degradado
          </span>
        )
      case 'down':
        return (
          <span className='inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-semibold text-white bg-rose-700 dark:bg-rose-800'>
            <XCircle className='size-3' />
            Fora do ar
          </span>
        )
      default:
        return (
          <span className='inline-flex items-center px-2 py-0.5 rounded text-xs font-medium text-slate-800 bg-slate-200 dark:bg-slate-800 dark:text-slate-200'>
            verificando...
          </span>
        )
    }
  }

  const getComponentBadge = (status: string) => {
    switch (status) {
      case 'ok':
        return (
          <span className='inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-semibold text-white bg-emerald-700 dark:bg-emerald-800'>
            <CheckCircle2 className='size-3' />
            OK
          </span>
        )
      case 'degraded':
        return (
          <span className='inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-semibold text-white bg-amber-700 dark:bg-amber-800'>
            <AlertCircle className='size-3' />
            Degradado
          </span>
        )
      default:
        return (
          <span className='inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-semibold text-white bg-rose-700 dark:bg-rose-800'>
            <XCircle className='size-3' />
            Fora do ar
          </span>
        )
    }
  }

  const getTaskStateBadge = (state: string) => {
    switch (state) {
      case 'active':
        return (
          <span className='inline-flex items-center px-2 py-0.5 rounded text-xs font-semibold text-white bg-blue-700 dark:bg-blue-800'>
            Em execução
          </span>
        )
      case 'reserved':
        return (
          <span className='inline-flex items-center px-2 py-0.5 rounded text-xs font-semibold text-white bg-amber-700 dark:bg-amber-800'>
            Reservada
          </span>
        )
      case 'scheduled':
        return (
          <span className='inline-flex items-center px-2 py-0.5 rounded text-xs font-semibold text-white bg-violet-700 dark:bg-violet-800'>
            Agendada
          </span>
        )
      default:
        return (
          <span className='inline-flex items-center px-2 py-0.5 rounded text-xs font-medium text-slate-800 bg-slate-200 dark:bg-slate-800 dark:text-slate-200'>
            Aguardando
          </span>
        )
    }
  }

  const getKindBadge = (kind: string) => {
    return kind === 'run' ? (
      <span className='inline-flex items-center px-2 py-0.5 rounded text-xs font-bold text-white bg-slate-900 dark:bg-slate-800'>
        Run
      </span>
    ) : (
      <span className='inline-flex items-center px-2 py-0.5 rounded text-xs font-bold text-white bg-fuchsia-800 dark:bg-fuchsia-900'>
        Publicação
      </span>
    )
  }

  return (
    <>
      <ViralHeader
        title='Observabilidade'
        subtitle='Saúde do sistema, fila do Celery e falhas recentes'
        health={health}
        isLoading={loading}
        onRefresh={() => {
          void loadData(false)
          void loadHealth()
        }}
      />

      <Main className='flex flex-col gap-6 p-4 sm:p-6 lg:p-8 max-w-[1600px] mx-auto w-full'>
        {/* Status geral */}
        <Card className='rounded-xl border border-border/80 bg-card shadow-xs overflow-hidden'>
          <CardHeader className='p-5 pb-3 border-b border-border/60 bg-muted/20'>
            <div className='flex items-center justify-between gap-3 flex-wrap'>
              <div>
                <CardTitle className='text-xs font-bold uppercase tracking-wider text-foreground flex items-center gap-2'>
                  <Gauge className='size-4' />
                  Status Geral
                </CardTitle>
                <CardDescription className='text-xs mt-0.5'>
                  {overview?.last_run
                    ? `Última run: ${overview.last_run.id.slice(0, 8)} · ${overview.last_run.stage} · ${overview.last_run.status}`
                    : 'Nenhuma execução registrada ainda.'}
                </CardDescription>
              </div>
              <div className='flex items-center gap-3'>
                <UpdatedAgo timestamp={lastUpdated} />
                {getOverallBadge(overview?.status)}
              </div>
            </div>
          </CardHeader>
          <CardContent className='p-5'>
            <div className='grid gap-3 sm:grid-cols-3'>
              <div className='rounded-lg border border-border/70 bg-muted/30 p-3'>
                <p className='text-[10px] uppercase font-bold text-muted-foreground'>
                  Runs em andamento
                </p>
                <p className='mt-1 text-xl font-bold text-foreground'>
                  {overview?.running_runs ?? '-'}
                </p>
              </div>
              <div className='rounded-lg border border-border/70 bg-muted/30 p-3'>
                <p className='text-[10px] uppercase font-bold text-muted-foreground'>
                  Falhas (últimas 24h)
                </p>
                <p className='mt-1 text-xl font-bold text-foreground'>
                  {overview?.failed_runs_24h ?? '-'}
                </p>
              </div>
              <div className='rounded-lg border border-border/70 bg-muted/30 p-3'>
                <p className='text-[10px] uppercase font-bold text-muted-foreground'>
                  Workers Celery
                </p>
                <p className='mt-1 text-xl font-bold text-foreground'>
                  {overview?.queue.workers ?? '-'}
                </p>
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Saúde por componente */}
        <Card className='rounded-xl border border-border/80 bg-card shadow-xs'>
          <CardHeader className='p-5 pb-3 border-b border-border/60'>
            <div>
              <CardTitle className='text-sm font-bold uppercase tracking-wider text-foreground'>
                Saúde por Componente
              </CardTitle>
              <CardDescription className='text-xs mt-0.5'>
                API, banco, Redis, worker, agendador e disco — com tempo de resposta
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent className='p-5'>
            {!overview ? (
              <div className='flex flex-col items-center justify-center py-8 text-center text-muted-foreground px-4'>
                <Activity className='size-10 opacity-30 mb-2' />
                <p className='text-sm font-semibold'>API sem resposta.</p>
                <p className='text-xs mt-0.5'>
                  Não foi possível carregar o retrato do sistema. Verifique se a API está no ar.
                </p>
              </div>
            ) : (
              <div className='grid gap-3 sm:grid-cols-2 lg:grid-cols-3'>
                {overview.components.map((component) => {
                  const Icon = COMPONENT_ICONS[component.name] ?? Server
                  return (
                    <div
                      key={component.name}
                      className='flex flex-col p-3 rounded-lg border border-border/70 bg-card shadow-2xs'
                    >
                      <div className='flex items-center justify-between mb-2'>
                        <div className='flex items-center gap-2'>
                          <div className='rounded p-1 bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300'>
                            <Icon className='size-3.5' />
                          </div>
                          <h4 className='text-xs font-bold text-foreground'>
                            {component.label}
                          </h4>
                        </div>
                        {getComponentBadge(component.status)}
                      </div>
                      <p className='text-[11px] text-muted-foreground'>
                        {component.detail}
                      </p>
                      {component.latency_ms !== null &&
                        component.latency_ms !== undefined && (
                          <p className='text-[11px] text-muted-foreground mt-1 font-mono'>
                            {component.latency_ms.toFixed(1)} ms
                          </p>
                        )}
                    </div>
                  )
                })}
              </div>
            )}
          </CardContent>
        </Card>

        {/* Fila agora */}
        <Card className='rounded-xl border border-border/80 bg-card shadow-xs'>
          <CardHeader className='p-5 pb-3 border-b border-border/60'>
            <div className='flex items-center justify-between'>
              <div>
                <CardTitle className='text-sm font-bold uppercase tracking-wider text-foreground'>
                  Fila Agora
                </CardTitle>
                <CardDescription className='text-xs mt-0.5'>
                  Tarefas aguardando, em execução, reservadas e agendadas no Celery
                </CardDescription>
              </div>
              <span className='inline-flex items-center px-2 py-0.5 rounded text-xs font-bold text-white bg-slate-900 dark:bg-slate-800'>
                {queue ? queue.queued + queue.active + queue.reserved + queue.scheduled : 0} tarefas
              </span>
            </div>
          </CardHeader>
          <CardContent className='p-5'>
            <div className='grid gap-3 grid-cols-2 lg:grid-cols-4 mb-4'>
              {[
                { label: 'Aguardando', value: queue?.queued ?? '-' },
                { label: 'Em execução', value: queue?.active ?? '-' },
                { label: 'Reservadas', value: queue?.reserved ?? '-' },
                { label: 'Agendadas', value: queue?.scheduled ?? '-' },
              ].map((stat) => (
                <div
                  key={stat.label}
                  className='rounded-lg border border-border/70 bg-muted/30 p-3'
                >
                  <p className='text-[10px] uppercase font-bold text-muted-foreground'>
                    {stat.label}
                  </p>
                  <p className='mt-1 text-xl font-bold text-foreground'>{stat.value}</p>
                </div>
              ))}
            </div>
            {!queue || queue.tasks.length === 0 ? (
              <div className='flex flex-col items-center justify-center py-8 text-center text-muted-foreground px-4'>
                <Activity className='size-10 opacity-30 mb-2' />
                <p className='text-sm font-semibold'>Nenhuma tarefa na fila.</p>
                <p className='text-xs mt-0.5'>
                  Quando a esteira disparar, as tarefas aparecem aqui.
                </p>
              </div>
            ) : (
              <div className='overflow-x-auto rounded-lg border border-border/70'>
                <Table>
                  <TableHeader className='bg-muted/25'>
                    <TableRow className='hover:bg-transparent border-b border-border/60'>
                      <TableHead className='text-xs font-bold text-foreground py-2.5 pl-5'>Tarefa</TableHead>
                      <TableHead className='text-xs font-bold text-foreground py-2.5'>Estado</TableHead>
                      <TableHead className='text-xs font-bold text-foreground py-2.5'>Worker</TableHead>
                      <TableHead className='text-xs font-bold text-foreground py-2.5'>Argumentos</TableHead>
                      <TableHead className='text-xs font-bold text-foreground py-2.5 pr-5'>Aguardando há</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {queue.tasks.map((task) => (
                      <TableRow
                        key={`${task.state}-${task.id}`}
                        className='hover:bg-muted/40 transition-colors border-b border-border/40'
                      >
                        <TableCell className='font-mono text-xs font-semibold text-foreground py-3 pl-5 max-w-64 truncate' title={task.name}>
                          {task.name}
                        </TableCell>
                        <TableCell className='py-3'>{getTaskStateBadge(task.state)}</TableCell>
                        <TableCell className='text-xs text-muted-foreground py-3'>
                          {task.worker ?? '-'}
                        </TableCell>
                        <TableCell className='text-xs text-muted-foreground py-3 max-w-64 truncate' title={task.args_summary ?? ''}>
                          {task.args_summary ?? '-'}
                        </TableCell>
                        <TableCell className='text-xs text-muted-foreground font-mono whitespace-nowrap py-3 pr-5'>
                          {task.waiting_seconds !== null && task.waiting_seconds !== undefined
                            ? `${task.waiting_seconds.toFixed(0)}s`
                            : task.eta
                              ? `até ${new Date(task.eta).toLocaleString('pt-BR')}`
                              : '-'}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Falhas recentes */}
        <Card className='rounded-xl border border-border/80 bg-card shadow-xs'>
          <CardHeader className='p-5 pb-3 border-b border-border/60'>
            <div className='flex items-center justify-between'>
              <div>
                <CardTitle className='text-sm font-bold uppercase tracking-wider text-foreground'>
                  Falhas Recentes
                </CardTitle>
                <CardDescription className='text-xs mt-0.5'>
                  Runs e publicações com falha, com o motivo — e o botão de tentar de novo
                </CardDescription>
              </div>
              <span className='inline-flex items-center px-2 py-0.5 rounded text-xs font-bold text-white bg-slate-900 dark:bg-slate-800'>
                {failuresTotal} {failuresTotal === 1 ? 'falha' : 'falhas'}
              </span>
            </div>
          </CardHeader>
          <CardContent className='p-0'>
            {failures.length === 0 ? (
              <div className='flex flex-col items-center justify-center py-12 text-center text-muted-foreground px-4'>
                <CheckCircle2 className='size-10 opacity-30 mb-2' />
                <p className='text-sm font-semibold'>Nenhuma falha recente.</p>
                <p className='text-xs mt-0.5'>
                  Quando uma run ou publicação falhar, ela aparece aqui com o motivo.
                </p>
              </div>
            ) : (
              <div className='overflow-x-auto'>
                <Table>
                  <TableHeader className='bg-muted/25'>
                    <TableRow className='hover:bg-transparent border-b border-border/60'>
                      <SortableHead
                        label='Tipo'
                        sortKey='kind'
                        currentSortBy={failuresSortBy}
                        currentSortDir={failuresSortDir}
                        onSort={handleSortFailures}
                        className='pl-5'
                      />
                      <TableHead className='text-xs font-bold text-foreground py-2.5'>Falha</TableHead>
                      <TableHead className='text-xs font-bold text-foreground py-2.5'>Estágio / Plataforma</TableHead>
                      <SortableHead
                        label='Início'
                        sortKey='occurred_at'
                        currentSortBy={failuresSortBy}
                        currentSortDir={failuresSortDir}
                        onSort={handleSortFailures}
                      />
                      <TableHead className='text-xs font-bold text-foreground py-2.5'>Duração</TableHead>
                      <TableHead className='text-xs font-bold text-foreground py-2.5'>Motivo</TableHead>
                      <TableHead className='text-xs font-bold text-foreground py-2.5 pr-5 text-right'>Ações</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {failures.map((failure) => (
                      <TableRow
                        key={`${failure.kind}-${failure.id}`}
                        className='hover:bg-muted/40 transition-colors border-b border-border/40'
                      >
                        <TableCell className='py-3 pl-5'>{getKindBadge(failure.kind)}</TableCell>
                        <TableCell className='text-xs text-foreground py-3 max-w-56 truncate' title={failure.title}>
                          {failure.title}
                        </TableCell>
                        <TableCell className='text-xs text-muted-foreground py-3'>
                          {failure.stage ?? failure.platform ?? '-'}
                        </TableCell>
                        <TableCell className='text-xs text-muted-foreground whitespace-nowrap py-3'>
                          {new Date(failure.occurred_at).toLocaleString('pt-BR')}
                        </TableCell>
                        <TableCell className='text-xs text-muted-foreground font-mono whitespace-nowrap py-3'>
                          {failure.duration_seconds
                            ? `${failure.duration_seconds.toFixed(1)}s`
                            : '-'}
                        </TableCell>
                        <TableCell className='text-xs text-muted-foreground py-3 max-w-80 truncate' title={failure.error_message ?? ''}>
                          {failure.error_message ?? 'motivo não registrado (ver logs)'}
                        </TableCell>
                        <TableCell className='py-3 pr-5 text-right'>
                          {failure.retryable && (
                            <Button
                              variant='outline'
                              size='sm'
                              disabled={retry.retrying}
                              onClick={() =>
                                retry.requestRetry({
                                  kind: failure.kind === 'run' ? 'run' : 'publication',
                                  id: failure.id,
                                  label: failure.title,
                                })
                              }
                              className='h-7 px-2.5 gap-1 text-xs font-semibold border-border shadow-2xs hover:bg-accent'
                            >
                              <RefreshCw className='size-3 shrink-0' />
                              Tentar de novo
                            </Button>
                          )}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
            {failuresTotal > 0 && (
              <ServerPagination
                page={failuresPage}
                pageSize={failuresPageSize}
                total={failuresTotal}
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
