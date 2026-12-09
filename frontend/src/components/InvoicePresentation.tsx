import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faEllipsis, faFilePdf, faSpinner } from '@fortawesome/free-solid-svg-icons'
import { ActionMenu, type ActionMenuItem } from './ActionMenu'
import { Badge } from './Badge'
import { openInvoicePdf } from '../lib/api/invoices'
import { CHF_PREFIX, formatChfAmount } from '../lib/numbers'
import type { Invoice } from '../types/api'
import { amountDueChf, hasCreditApplied } from '../features/invoices/invoiceCredits'
import { isPartlyPaid, paymentState } from '../features/invoices/invoiceStatus'
import { IssueText } from './IssueText'

export function InvoiceLink({ invoice, from, period, children, className }: {
    invoice: Pick<Invoice, 'id' | 'invoice_number'>
    from: string
    period?: { period_start: string; period_end: string }
    children?: ReactNode
    className?: string
}) {
    return (
        <Link
            to={`/billing/invoices/${invoice.id}`}
            state={{ from, ...period }}
            className={className}
        >
            {children ?? invoice.invoice_number}
        </Link>
    )
}

/** Pass `paidChf` where it is known, so a partly paid invoice says so. */
export function InvoiceStatusBadge({ status, paidChf, variant = 'badge' }: {
    status: Invoice['status']
    paidChf?: Invoice['paid_chf']
    variant?: 'badge' | 'plain'
}) {
    const { t } = useTranslation()
    const partlyPaid = isPartlyPaid({ status, paid_chf: paidChf })
    const label = partlyPaid ? t('invoice.status.partlyPaid')
        : status ? t(`invoice.status.${status}`) : ''
    if (variant === 'plain') {
        let className = 'muted'
        if (status === 'cancelled') className = 'error-text'
        else if (partlyPaid) className = 'invoice-status-partly-paid'
        else if (['draft', 'approved', 'sent', 'paid'].includes(status)) className = `invoice-status-${status}`
        return <span className={className}>{label}</span>
    }
    return <Badge status={status} domain="invoice">{label}</Badge>
}

/**
 * What a participant needs to know: whether to pay, and by when. Never the
 * workflow status. Overdue is a concrete problem and reads as issue text; the
 * other states are plain text, nothing green.
 */
export function InvoicePaymentState({ invoice }: {
    invoice: Pick<Invoice, 'status' | 'due_date' | 'paid_chf' | 'outstanding_chf' | 'total_chf' | 'amount_due_chf'>
}) {
    const { t } = useTranslation()
    const state = paymentState(invoice)
    if (state === null) {
        return invoice.status === 'cancelled'
            ? <span className="error-text">{t('invoice.status.cancelled')}</span>
            : <span className="muted">-</span>
    }
    if (state === 'overdue') return <IssueText>{t('invoice.payment.overdue')}</IssueText>
    return <span>{t(`invoice.payment.${state}`)}</span>
}

/** `currency={false}` drops "CHF" where the column header already names it. */
export function InvoiceAmount({ value, currency = true }: { value: Invoice['total_chf'] | null; currency?: boolean }) {
    if (value === null) return <span className="muted">-</span>
    return <InvoiceMoney value={Number(value)} currency={currency} />
}

function InvoiceMoney({ value, currency }: { value: number; currency: boolean }) {
    return <>{currency && <span className="invoice-currency-prefix">{CHF_PREFIX}</span>}{formatChfAmount(value)}</>
}

/**
 * The invoice total and, where credit notes were set against it, the amount
 * due beneath it (#388).
 */
export function InvoiceTotal({ invoice, currency = true }: {
    invoice: Pick<Invoice, 'status' | 'total_chf' | 'credit_applied_chf' | 'amount_due_chf'>
    currency?: boolean
}) {
    const { t } = useTranslation()
    const due = amountDueChf(invoice)
    return (
        <>
            <InvoiceAmount value={invoice.total_chf} currency={currency} />
            {hasCreditApplied(invoice) && (
                <small className="muted invoice-amount-due" style={{ display: 'block' }}>
                    {t('invoice.amountDue')}: <InvoiceMoney value={due} currency={currency} />
                </small>
            )}
        </>
    )
}

/** Presentation only: callers decide whether PDF access is allowed and pass local pending state. */
export function InvoicePdfCell({ invoice, pending = false, keepExistingDuringPending = false, buttonClassName = 'table-inline-link', ariaLabel }: {
    invoice: Invoice | null
    pending?: boolean
    keepExistingDuringPending?: boolean
    buttonClassName?: string
    ariaLabel?: string
}) {
    const { t } = useTranslation()
    if (!invoice) return <span className="muted">-</span>
    const regenerating = pending || invoice.pdf_status === 'pending'
    if (regenerating && (!keepExistingDuringPending || !invoice.pdf_url)) {
        return (
            <Badge tone="info" role="status">
                <FontAwesomeIcon icon={faSpinner} spin fixedWidth aria-hidden="true" />
                {t('pages.invoices.pdfGenerating')}
            </Badge>
        )
    }
    if (invoice.pdf_status === 'failed' && !invoice.pdf_url) {
        return (
            <IssueText title={t('pages.invoices.pdfFailedHint')}>{t('pages.invoices.pdfFailed')}</IssueText>
        )
    }
    if (!invoice.pdf_url) return <span className="muted">{t('pages.invoices.pdfMissing')}</span>
    return (
        <button type="button" onClick={() => void openInvoicePdf(invoice.id)} className={buttonClassName} aria-label={ariaLabel}>
            <FontAwesomeIcon icon={faFilePdf} fixedWidth aria-hidden="true" />
            {t('common.openPdf')}
        </button>
    )
}

/** Minimal action a standalone button renders: no menu key or section. */
export type InvoiceButtonAction = Pick<ActionMenuItem, 'label' | 'icon' | 'onClick' | 'disabled' | 'danger'>

/** `secondary` outlines the button where a page-level primary action leads. */
export type InvoiceButtonVariant = 'primary' | 'secondary'

export function InvoiceActionButton({ action, compact = true, variant = 'primary' }: {
    action: InvoiceButtonAction
    compact?: boolean
    variant?: InvoiceButtonVariant
}) {
    return (
        <button
            className={`button button-${action.danger ? 'danger' : variant}${compact ? ' button-compact' : ''}`}
            type="button"
            disabled={action.disabled}
            onClick={action.onClick}
        >
            {action.icon}
            {action.label}
        </button>
    )
}

/** Eligibility and read-only restrictions remain with the caller. */
export function InvoiceRowActions({ primary, menuItems = [], children, variant }: {
    primary?: InvoiceButtonAction | null
    menuItems?: ActionMenuItem[]
    children?: ReactNode
    variant?: InvoiceButtonVariant
}) {
    const { t } = useTranslation()
    return (
        <div className="invoice-row-actions">
            {primary && <InvoiceActionButton action={primary} variant={variant} />}
            {children}
            {menuItems.length > 0 && (
                <ActionMenu
                    label={t('pages.invoices.moreActions')}
                    iconOnly
                    icon={<FontAwesomeIcon icon={faEllipsis} fixedWidth />}
                    items={menuItems}
                />
            )}
        </div>
    )
}
