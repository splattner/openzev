import { faDownload, faXmark } from '@fortawesome/free-solid-svg-icons'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { useMutation, useQuery } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { FormModal } from '../../components/FormModal'
import { Notice } from '../../components/Notice'
import { formatApiError } from '../../lib/api/errors'
import { queryKeys } from '../../lib/api/queryKeys'
import { exportZevArchive, fetchTransferSections } from '../../lib/api/zevTransfer'
import { downloadBlob } from '../../lib/downloadBlob'
import { useToast } from '../../lib/toast'
import { TransferSectionPicker } from './TransferSectionPicker'
import { DEFAULT_SECTIONS, type TransferSectionName } from './transferSections'
import { FormModalCancelButton } from '../../components/FormModalFooter'

type ZevExportModalProps = {
  isOpen: boolean
  zevId: string
  zevName: string
  onClose: () => void
}

// Start with the local structure sections. Loading the server's list must not reset the selection.
const DATA_SECTIONS: TransferSectionName[] = ['readings', 'supplementary_data', 'invoices', 'invoice_pdfs', 'delivered_documents']
const INITIAL_SELECTION: TransferSectionName[] = DEFAULT_SECTIONS.map(
  (section) => section.name,
).filter((name) => !DATA_SECTIONS.includes(name))

export function ZevExportModal({ isOpen, zevId, zevName, onClose }: ZevExportModalProps) {
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const [selected, setSelected] = useState<TransferSectionName[]>(INITIAL_SELECTION)
  const actions = useRef<HTMLDivElement>(null)
  const request = useRef<AbortController | null>(null)

  const sectionsQuery = useQuery({
    queryKey: queryKeys.zev.transferSections(),
    queryFn: fetchTransferSections,
    enabled: isOpen,
  })
  const sections = sectionsQuery.data ?? DEFAULT_SECTIONS

  const { mutate, reset, isPending, isError, error } = useMutation({
    mutationFn: (signal: AbortSignal) => exportZevArchive(zevId, selected, signal),
  })
  useEffect(() => {
    reset()
    if (isOpen) setSelected(INITIAL_SELECTION)
    return () => request.current?.abort()
  }, [isOpen, zevId, reset])
  useEffect(() => {
    if (isError) actions.current?.scrollIntoView?.({ block: 'nearest' })
  }, [isError])

  function download() {
    request.current = new AbortController()
    mutate(request.current.signal, {
      onSuccess: ({ blob, filename }, signal) => {
        if (signal.aborted) return
        downloadBlob(blob, filename)
        pushToast(t('zevTransfer.exportSuccess'), 'success')
        onClose()
      },
    })
  }

  return (
    <FormModal isOpen={isOpen} title={t('zevTransfer.exportTitle')} onClose={onClose} saving={isPending}>
      <div style={{ display: 'grid', gap: '1.25rem' }}>
        <p className="muted m-0">
          {t('zevTransfer.exportDescription', { name: zevName })}
        </p>

        <div className="warning-banner">{t('zevTransfer.personalDataWarning')}</div>

        <TransferSectionPicker
          sections={sections}
          selected={selected}
          onChange={next => {
            if (isError) reset()
            setSelected(next)
          }}
          disabled={isPending}
        />

        {selected.includes('supplementary_data') && (
          <div className="warning-banner">{t('zevTransfer.supplementaryNote')}</div>
        )}

        <div ref={actions} style={{ display: 'grid', gap: '1rem', scrollMarginBottom: '1rem' }}>
          {isError && (
            <Notice tone="error">
              <span style={{ overflowWrap: 'anywhere' }}>{formatApiError(error, t('zevTransfer.exportFailed'))}</span>
            </Notice>
          )}

          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.5rem' }}>
            <FormModalCancelButton onCancel={onClose} icon={<FontAwesomeIcon icon={faXmark} fixedWidth />} />
            <button
              className="button button-primary"
              type="button"
              disabled={selected.length === 0 || isPending}
              onClick={download}
            >
              <FontAwesomeIcon icon={faDownload} fixedWidth />
              {isPending ? t('zevTransfer.exporting') : t('zevTransfer.download')}
            </button>
          </div>
        </div>
      </div>
    </FormModal>
  )
}
