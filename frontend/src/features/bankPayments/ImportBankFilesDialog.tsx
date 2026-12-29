import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faFileImport } from '@fortawesome/free-solid-svg-icons'
import { useMutation, useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { FormModal } from '../../components/FormModal'
import { FormModalFooter } from '../../components/FormModalFooter'
import { Notice } from '../../components/Notice'
import { fetchBankTransactions, importBankFile } from '../../lib/api/bankPayments'
import { formatApiError } from '../../lib/api/errors'
import { queryKeys } from '../../lib/api/queryKeys'
import type { BankImportResult } from '../../types/api'
import { summarizeImports } from './bankPayments'

type ImportBankFilesDialogProps = {
  zevId: string
  /** Throws when the user may no longer write in this community. */
  assertWritable: () => void
  onImported: () => void
  onClose: () => void
}

type Outcome = { results: BankImportResult[]; failures: { name: string; message: string }[] }

/** Upload camt.054 files one after the other; a file that fails does not stop the next. */
export function ImportBankFilesDialog({ zevId, assertWritable, onImported, onClose }: ImportBankFilesDialogProps) {
  const { t } = useTranslation()
  const [files, setFiles] = useState<File[]>([])
  const [submitted, setSubmitted] = useState(false)
  const busy = useRef(false)

  const upload = useMutation({
    mutationFn: async (): Promise<Outcome> => {
      const outcome: Outcome = { results: [], failures: [] }
      for (const [index, file] of files.entries()) {
        try {
          assertWritable()
        } catch {
          for (const skipped of files.slice(index)) {
            outcome.failures.push({ name: skipped.name, message: t('pages.bankPayments.import.stopped') })
          }
          break
        }
        try {
          outcome.results.push(await importBankFile(zevId, file))
        } catch (error) {
          const message = axios.isAxiosError(error) && error.response?.status === 413
            ? t('apiErrors.camtTooLarge', { value: 8 })
            : formatApiError(error, t('common.error'))
          outcome.failures.push({ name: file.name, message })
        }
      }
      return outcome
    },
    onSettled: () => {
      // A failed response can follow one or more committed bookings.
      onImported()
      busy.current = false
    },
  })

  const missing = submitted && files.length === 0
  const submit = (event: FormEvent) => {
    event.preventDefault()
    setSubmitted(true)
    if (!files.length || busy.current) return
    busy.current = true
    upload.mutate()
  }
  return (
    <FormModal isOpen title={t('pages.bankPayments.import.title')} onClose={onClose} size="sm"
      saving={upload.isPending} dirty={upload.data ? false : undefined}>
      {upload.data ? <ImportOutcome zevId={zevId} outcome={upload.data} onClose={onClose} /> : (
        <form className="inline-form grid" onSubmit={submit} noValidate>
          <label className="grid-span-full">
            <span>{t('pages.bankPayments.import.files')}</span>
            <input
              type="file"
              multiple
              accept=".xml,application/xml,text/xml"
              disabled={upload.isPending}
              onChange={(event) => setFiles([...(event.target.files ?? [])])}
              aria-invalid={missing || undefined}
              aria-describedby="bank-files-hint"
              required
            />
            <small id="bank-files-hint" className={missing ? 'text-error' : 'muted'}>
              {missing ? t('pages.bankPayments.import.missing') : t('pages.bankPayments.import.hint')}
            </small>
          </label>
          {upload.isError && <p role="alert" className="text-error grid-span-full m-0">{t('common.error')}</p>}
          <FormModalFooter
            onCancel={onClose}
            isPending={upload.isPending}
            submitIcon={<FontAwesomeIcon icon={faFileImport} fixedWidth />}
            submitLabel={t('pages.bankPayments.import.submit')}
            pendingLabel={t('pages.bankPayments.import.running')}
          />
        </form>
      )}
    </FormModal>
  )
}

function focusOutcome(node: HTMLDivElement | null) {
  node?.focus()
}

function ImportOutcome({ zevId, outcome, onClose }: { zevId: string; outcome: Outcome; onClose: () => void }) {
  const { t } = useTranslation()
  const { results, failures } = outcome
  const summary = summarizeImports(results)
  // A later file may already have settled a payment reported by an earlier one.
  const queue = useQuery({
    queryKey: queryKeys.bankPayments.transactions(zevId, 'open', 1),
    queryFn: () => fetchBankTransactions(zevId, 'open', 1),
    enabled: results.length > 0,
  })
  const lines = ([
    ['booked', summary.booked_count],
    ['reversed', summary.reversed_count],
    ['duplicate', summary.duplicate_count],
    ['skipped', summary.skipped_count],
  ] as const).filter(([, count]) => count > 0)

  return (
    <div className="grid" role="status" tabIndex={-1} ref={focusOutcome}>
      {failures.map((failure, index) => (
        <Notice key={index} tone="error"><strong>{failure.name}</strong>: {failure.message}</Notice>
      ))}
      {lines.length > 0 ? (
        <ul className="m-0">
          {lines.map(([key, count]) => <li key={key}>{t(`pages.bankPayments.import.result.${key}`, { count })}</li>)}
        </ul>
      ) : results.length > 0 && !summary.otherZevs.length && !results.some(row => row.review_count) && <p className="m-0">{t('pages.bankPayments.import.result.empty')}</p>}
      {results.length > 0 && queue.isSuccess && !queue.isFetching && (
        <p className="m-0">{t('pages.bankPayments.import.result.review', { count: queue.data.count })}</p>
      )}
      {results.length > 0 && queue.isError && <Notice tone="error">{t('pages.bankPayments.failed')}</Notice>}
      {summary.otherZevs.length > 0 && (
        <Notice tone="warning">
          {t('pages.bankPayments.import.result.otherZevs', {
            communities: summary.otherZevs.map(({ name, count }) => `${name} (${count})`).join(', '),
          })}
        </Notice>
      )}
      <div className="dialog-actions">
        <button type="button" className="button button-primary" onClick={onClose}>{t('common.close')}</button>
      </div>
    </div>
  )
}
