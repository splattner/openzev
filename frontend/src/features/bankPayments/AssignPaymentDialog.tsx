import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faMoneyBillWave } from '@fortawesome/free-solid-svg-icons'
import { useQuery } from '@tanstack/react-query'
import { useMemo, useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { FormModal } from '../../components/FormModal'
import { FormModalFooter } from '../../components/FormModalFooter'
import { Notice } from '../../components/Notice'
import { fetchInvoices } from '../../lib/api/invoices'
import { queryKeys } from '../../lib/api/queryKeys'
import { formatShortDate, useAppSettings } from '../../lib/appSettings'
import { formatChf } from '../../lib/numbers'
import type { BankTransaction } from '../../types/api'
import { assignmentChoices, defaultAmount, type BankInvoiceChoice } from './bankPayments'

type AssignPaymentDialogProps = {
  payment: BankTransaction
  isPending: boolean
  /** Settles when the server has answered. */
  onSubmit: (values: { invoice: string; amount_chf: string }) => Promise<void>
  onClose: () => void
}

/** Book a payment the import could not place, in full or in part, on an unpaid invoice. */
export function AssignPaymentDialog(props: AssignPaymentDialogProps) {
  const { t } = useTranslation()
  return (
    <FormModal isOpen title={t('pages.bankPayments.assign.title')} onClose={props.onClose} size="xs" saving={props.isPending}>
      <AssignPaymentForm {...props} />
    </FormModal>
  )
}

function AssignPaymentForm({ payment, isPending, onSubmit, onClose }: AssignPaymentDialogProps) {
  const { t } = useTranslation()
  const { settings } = useAppSettings()
  const invoicesQuery = useQuery({
    queryKey: queryKeys.invoices.list(payment.zev, { status: 'sent' }),
    queryFn: () => fetchInvoices(payment.zev, { status: 'sent' }),
  })
  const { matching, other } = useMemo(
    () => assignmentChoices(payment, invoicesQuery.data ?? []), [payment, invoicesQuery.data],
  )
  const [selection, setSelection] = useState<string | null>(null)
  const invoiceId = selection ?? (matching.length === 1 ? matching[0].id : '')
  const chosen = [...matching, ...other].find((choice) => choice.id === invoiceId)
  const [typedAmount, setTypedAmount] = useState<string | null>(null)
  const amount = typedAmount ?? defaultAmount(payment, chosen)
  const [submitted, setSubmitted] = useState(false)
  // Two quick clicks come before `isPending`, and would book a part of the payment twice.
  const busy = useRef(false)

  const value = Number(amount)
  const limit = Number(defaultAmount(payment, chosen))
  const amountError = !(value > 0)
    ? t('pages.invoiceDetail.payments.amountPositive')
    : !/^\d+(?:\.\d{1,2})?$/.test(amount)
      ? t('pages.bankPayments.assign.amountPrecision')
      : value > limit
        ? t('pages.bankPayments.assign.amountTooHigh', { amount: formatChf(limit) })
        : null
  const invoiceMissing = submitted && !chosen

  const submit = (event: FormEvent) => {
    event.preventDefault()
    setSubmitted(true)
    if (!chosen || amountError || busy.current) return
    busy.current = true
    void onSubmit({ invoice: chosen.id, amount_chf: value.toFixed(2) }).finally(() => { busy.current = false })
  }
  const option = (choice: BankInvoiceChoice) => (
    <option key={choice.id} value={choice.id}>
      {t('pages.bankPayments.assign.option', { number: choice.invoice_number, participant: choice.participant_name })}
    </option>
  )

  return (
    <form className="inline-form grid" onSubmit={submit} noValidate>
      <p className="m-0 grid-span-full">
        {t('pages.bankPayments.assign.payment', {
          amount: formatChf(Number(payment.remaining)),
          date: formatShortDate(payment.booked_on, settings),
          payer: payment.debtor_name || t('pages.bankPayments.unknownPayer'),
        })}
        {payment.remittance && <><br /><span className="muted">{payment.remittance}</span></>}
      </p>
      {invoicesQuery.isError && (
        <div className="grid-span-full">
          <Notice tone="error" onRetry={() => void invoicesQuery.refetch()} isRetrying={invoicesQuery.isFetching}>
            {t('pages.bankPayments.assign.invoicesFailed')}
          </Notice>
        </div>
      )}
      <label className="grid-span-full">
        <span>{t('pages.bankPayments.assign.invoice')}</span>
        <select
          value={chosen ? invoiceId : ''}
          disabled={isPending || invoicesQuery.isLoading}
          onChange={(event) => { setSelection(event.target.value); setTypedAmount(null) }}
          aria-invalid={invoiceMissing || undefined}
          aria-describedby={invoiceMissing ? 'assign-invoice-error' : chosen ? 'assign-outstanding' : undefined}
          required
        >
          <option value="">{invoicesQuery.isLoading ? t('common.loading') : t('pages.bankPayments.assign.choose')}</option>
          {matching.length > 0 && <optgroup label={t('pages.bankPayments.assign.matching')}>{matching.map(option)}</optgroup>}
          {other.length > 0 && <optgroup label={t('pages.bankPayments.assign.other')}>{other.map(option)}</optgroup>}
        </select>
        {chosen && (
          <small id="assign-outstanding" className="muted">
            {t('pages.bankPayments.assign.outstanding', { amount: formatChf(Number(chosen.outstanding_chf)) })}
          </small>
        )}
        {invoiceMissing && <small id="assign-invoice-error" className="text-error">{t('pages.bankPayments.assign.invoiceMissing')}</small>}
      </label>
      <label>
        <span>{t('pages.invoiceDetail.payments.amount')}</span>
        <input
          type="number"
          inputMode="decimal"
          step="0.01"
          min="0.01"
          max={limit}
          value={amount}
          disabled={isPending || invoicesQuery.isLoading}
          onChange={(event) => { setSelection(invoiceId); setTypedAmount(event.target.value) }}
          aria-invalid={amountError ? true : undefined}
          aria-describedby={amountError ? 'assign-amount-error' : undefined}
          required
        />
        {amountError && <small id="assign-amount-error" className="text-error">{amountError}</small>}
      </label>
      <FormModalFooter
        onCancel={onClose}
        isPending={isPending}
        disabled={invoicesQuery.isLoading || invoicesQuery.isError}
        submitIcon={<FontAwesomeIcon icon={faMoneyBillWave} fixedWidth />}
        submitLabel={t('pages.bankPayments.assign.submit')}
      />
    </form>
  )
}
