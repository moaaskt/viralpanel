import { ConfirmDialog } from '@/components/confirm-dialog'
import type { RetryTarget } from '@/hooks/use-retry-action'

type RetryConfirmDialogProps = {
  target: RetryTarget | null
  retrying: boolean
  onCancel: () => void
  onConfirm: () => void
}

/**
 * Confirmação do retry (mesmo diálogo nas três telas).
 * Run falhada: avisa que uma nova execução começa do zero.
 * Publicação falhada: pede confirmação porque o efeito sai do sistema
 * e vai para a rede social.
 */
export function RetryConfirmDialog({
  target,
  retrying,
  onCancel,
  onConfirm,
}: RetryConfirmDialogProps) {
  if (!target) return null
  const isRun = target.kind === 'run'
  return (
    <ConfirmDialog
      open={!!target}
      onOpenChange={(open) => {
        if (!open) onCancel()
      }}
      title={isRun ? 'Tentar a execução de novo?' : 'Publicar de novo?'}
      desc={
        isRun
          ? `Uma nova execução vai começar do zero para a run ${target.label}. A falha original continua no histórico.`
          : `Publicar de novo ${target.label}? A publicação vai para a rede agora.`
      }
      confirmText='Tentar de novo'
      cancelBtnText='Cancelar'
      isLoading={retrying}
      handleConfirm={onConfirm}
    />
  )
}
