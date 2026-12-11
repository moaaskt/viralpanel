import { useCallback, useState } from 'react'
import { toast } from 'sonner'
import { retryPublication, retryRun } from '@/services/api'

export type RetryTarget = {
  kind: 'run' | 'publication'
  id: string
  label: string
}

type AxiosErrorLike = {
  response?: { data?: { detail?: string } }
  message?: string
}

function errorDetail(err: unknown): string | undefined {
  const axiosErr = err as AxiosErrorLike
  return axiosErr.response?.data?.detail || axiosErr.message
}

/**
 * Ação de retry compartilhada (Pipeline, Publicações e Observabilidade):
 * confirmação, proteção contra clique duplicado e toast de resultado.
 * `origin` registra de qual tela veio a tentativa.
 */
export function useRetryAction(origin: string, onSuccess: () => void) {
  const [confirmTarget, setConfirmTarget] = useState<RetryTarget | null>(null)
  const [retrying, setRetrying] = useState(false)

  const requestRetry = useCallback((target: RetryTarget) => {
    setConfirmTarget(target)
  }, [])

  const cancelRetry = useCallback(() => {
    setConfirmTarget((current) => (retrying ? current : null))
  }, [retrying])

  const confirmRetry = useCallback(async () => {
    if (!confirmTarget || retrying) return
    setRetrying(true)
    try {
      if (confirmTarget.kind === 'run') {
        const res = await retryRun(confirmTarget.id, origin)
        toast.success('Nova execução disparada!', { description: res.message })
      } else {
        const pub = await retryPublication(confirmTarget.id, origin)
        toast.success('Publicação tentada de novo!', {
          description:
            pub.status === 'published'
              ? `Publicado em ${pub.platform}.`
              : `Nova tentativa registrada como ${pub.status}.`,
        })
      }
      setConfirmTarget(null)
      onSuccess()
    } catch (err: unknown) {
      toast.error('Não foi possível tentar de novo', {
        description: errorDetail(err),
      })
    } finally {
      setRetrying(false)
    }
  }, [confirmTarget, retrying, origin, onSuccess])

  return { confirmTarget, retrying, requestRetry, cancelRetry, confirmRetry }
}
