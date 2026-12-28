import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faPaperPlane } from '@fortawesome/free-solid-svg-icons'
import { onlineManager, useMutation, useQueryClient } from '@tanstack/react-query'
import { useRef, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { FormModal } from '../../components/FormModal'
import { FormModalFooter } from '../../components/FormModalFooter'
import { Notice } from '../../components/Notice'
import { formatApiError } from '../../lib/api/errors'
import { queryKeys } from '../../lib/api/queryKeys'
import type { DeliveryResult } from '../../types/api'
import type { Recipients } from './AudienceFields'
import { DeliveryResultNotice } from './DeliveryResultNotice'

export type DeliveryActionProps = {
  onClose: () => void
  zevId: string
  recipients: Recipients
}

export function useDelivery(deliver: () => Promise<DeliveryResult>, upload?: { zevId: string; unconfirmed: (error: unknown) => boolean }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [offline, setOffline] = useState(false)
  const sending = useRef(false)
  const mutation = useMutation({
    mutationFn: deliver,
    // A delivery must never wait in the offline mutation queue.
    networkMode: 'always',
    retry: false,
    onError: () => { sending.current = false },
    onSettled: (_, error) => {
      if (error && !upload?.unconfirmed(error)) return
      if (upload) {
        // A first read started before delivery could still return an empty list.
        void queryClient.cancelQueries({
          queryKey: queryKeys.inbox.list('outbox', { zevId: upload.zevId }),
          predicate: query => query.state.data === undefined && query.state.fetchStatus !== 'idle',
        })
      }
      void queryClient.invalidateQueries({ queryKey: queryKeys.inbox.all })
    },
  })

  function send() {
    if (sending.current) return
    if (!onlineManager.isOnline()) return setOffline(true)
    sending.current = true
    setOffline(false)
    mutation.mutate()
  }

  const error = offline ? t('common.offlineSave') : mutation.isError ? formatApiError(mutation.error, t('common.error')) : null
  return { send, error, failure: mutation.error, reset: mutation.reset, isPending: mutation.isPending, result: mutation.data }
}

type DeliveryFormProps = {
  onClose: () => void
  title: string
  dirty: boolean
  delivery: ReturnType<typeof useDelivery>
  onSubmit: () => void
  disabled: boolean
  submitLabel: string
  children: ReactNode
}

/** Track the draft itself, independent of when recipient controls appear or disappear. */
export function DeliveryDialog({ onClose, title, dirty, delivery, onSubmit, disabled, submitLabel, children }: DeliveryFormProps) {
  const { isPending, error, result } = delivery
  const { t } = useTranslation()
  return (
    <FormModal isOpen title={title} onClose={onClose} size="md" dirty={!result && dirty} saving={isPending}>
      {result ? (
        <div className="grid">
          <DeliveryResultNotice result={result} />
          <div className="dialog-actions">
            <button autoFocus type="button" className="button button-primary" onClick={onClose}>{t('common.close')}</button>
          </div>
        </div>
      ) : (
        <form className="inline-form grid" onSubmit={event => {
          event.preventDefault()
          if (!disabled) onSubmit()
        }} noValidate>
          {children}
          {error && <div className="grid-span-full"><Notice tone="error">{error}</Notice></div>}
          <FormModalFooter
            onCancel={onClose}
            isPending={isPending}
            disabled={disabled}
            submitIcon={<FontAwesomeIcon icon={faPaperPlane} fixedWidth />}
            submitLabel={submitLabel}
          />
        </form>
      )}
    </FormModal>
  )
}
