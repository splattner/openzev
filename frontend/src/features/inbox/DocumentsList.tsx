import { SortableHeader, useTableSorting } from '../../components/tableSorting'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faDownload } from '@fortawesome/free-solid-svg-icons'
import { useTranslation } from 'react-i18next'
import { Badge } from '../../components/Badge'
import { IssueText } from '../../components/IssueText'
import { InvoicePaymentState, InvoiceTotal } from '../../components/InvoicePresentation'
import { formatShortDate, useAppSettings } from '../../lib/appSettings'
import { formatBytes, formatChf, formatChfAmount } from '../../lib/numbers'
import { downloadInboxDocument } from '../../lib/api/inbox'
import { downloadBlob } from '../../lib/downloadBlob'
import { useToast } from '../../lib/toast'
import type { DeliveredDocument } from '../../types/api'
import { documentCaption, documentStanding, KIND_ICON } from './documentPresentation'
import './DocumentCards.css'

export function StandingBadge({ document }: { document: DeliveredDocument }) {
  const { t } = useTranslation()
  const standing = documentStanding(document)
  if (!standing) return null
  return (
    <Badge status={standing} domain="documentStanding">
      {t(`inbox.standing.${standing}`)}
    </Badge>
  )
}

/** Fetch the PDF through the API (it is never served from a media URL) and save it. */
export function useDownloadDocument() {
  const { t } = useTranslation()
  const { pushToast } = useToast()
  return (document: DeliveredDocument) =>
    downloadInboxDocument(document.id)
      .then((blob) => downloadBlob(blob, document.file_name || `${document.title}.pdf`))
      .catch(() => pushToast(t('inbox.downloadError'), 'error'))
}

/** The amount of an invoice (with what is due after credit) or of a credit note (with what is left). */
function AmountCell({ document, currency = true }: { document: DeliveredDocument; currency?: boolean }) {
  const { t } = useTranslation()
  if (document.invoice_figures) return <InvoiceTotal invoice={document.invoice_figures} currency={currency} />
  const credit = document.credit_figures
  if (!credit) return null
  const format = currency ? formatChf : formatChfAmount
  return (
    <>
      {format(Number(credit.amount_chf))}
      <small className="muted doc-note">{t('inbox.credit.remaining', { amount: format(Number(credit.remaining_chf)) })}</small>
    </>
  )
}

/**
 * Read invoice status, open reading corrections and remaining credit from live records. The
 * downloaded file stays as delivered, even after replacement or withdrawal.
 */
function StatusCell({ document }: { document: DeliveredDocument }) {
  const { t } = useTranslation()
  const invoice = document.invoice_figures
  if (invoice) {
    return (
      <>
        <InvoicePaymentState invoice={invoice} />
        {invoice.open_data_impact_count > 0 && (
          <div className="doc-issue">
            <IssueText tone="warning" title={t('pages.invoices.dataReview.issuedNotice', { count: invoice.open_data_impact_count })}>
              {t('pages.invoices.dataReview.badge')}
            </IssueText>
          </div>
        )}
      </>
    )
  }
  const credit = document.credit_figures
  if (credit) {
    return (
      <>
        <Badge status={credit.status} domain="credit">
          {t(`pages.invoiceDetail.credits.status.${credit.status}`)}
        </Badge>
        {credit.applied_to.map((application) => (
          <small key={application.invoice_number} className="muted doc-note">
            {t('pages.invoiceDetail.credits.appliedTo', {
              invoice: application.invoice_number,
              amount: formatChf(Number(application.amount_chf)),
            })}
          </small>
        ))}
      </>
    )
  }
  return <StandingBadge document={document} />
}

/** Whether the status cell of a document has anything to show. */
function hasStatus(document: DeliveredDocument): boolean {
  return !!(document.invoice_figures || document.credit_figures || documentStanding(document))
}

/** List deliveries newest first, with balances and status for invoices and credit notes. */
export function DocumentsList({ documents, showCommunity }: { documents: readonly DeliveredDocument[]; showCommunity: boolean }) {
  const { t } = useTranslation()
  const { settings } = useAppSettings()
  const download = useDownloadDocument()
  const showAmount = documents.some((document) => document.invoice_figures || document.credit_figures)
  // Status only earns its column when a row has something to say, as for the amount.
  const showStatus = documents.some(hasStatus)

  const sorting = useTableSorting(documents, {
    document: row => row.title,
    community: row => row.zev_name,
    delivered: row => row.delivered_at,
    amount: row => row.invoice_figures || row.credit_figures ? Number(row.invoice_figures?.total_chf ?? row.credit_figures?.amount_chf) : null,
    status: row => row.invoice_figures?.status ?? row.credit_figures?.status ?? documentStanding(row),
  })
  const meta = (document: DeliveredDocument) =>
    [
      documentCaption(document, t(`inbox.kind.${document.kind}`)),
      document.credit_figures?.source_invoice_number ? `${t('inbox.credit.forInvoice')} ${document.credit_figures.source_invoice_number}` : null,
      document.size_bytes != null ? formatBytes(document.size_bytes) : null,
    ].filter(Boolean).join(' · ')
  const downloadButton = (document: DeliveredDocument, compact: boolean) => (
    <button
      type="button"
      className={`button button-secondary${compact ? ' button-compact' : ''}`}
      aria-label={t('inbox.downloadLabel', { title: document.title })}
      onClick={() => void download(document)}
    >
      <FontAwesomeIcon icon={faDownload} fixedWidth />
      {t('inbox.download')}
    </button>
  )

  return (
    <section className="table-card" aria-label={t('inbox.title')}>
      <div className="table-scroll doc-wide">
        <table className="billing-workflow-table">
          <thead>
            <tr>
              <SortableHeader {...sorting.header('document')} scope="col">{t('inbox.outbox.col.document')}</SortableHeader>
              {showCommunity && <SortableHeader {...sorting.header('community')} scope="col">{t('inbox.col.community')}</SortableHeader>}
              <SortableHeader {...sorting.header('delivered')} scope="col">{t('inbox.outbox.col.delivered')}</SortableHeader>
              {showAmount && <SortableHeader {...sorting.header('amount')} scope="col" className="numeric">{t('inbox.col.amount')}</SortableHeader>}
              {showStatus && <SortableHeader {...sorting.header('status')} scope="col">{t('inbox.outbox.col.status')}</SortableHeader>}
              <th scope="col">{t('inbox.outbox.col.actions')}</th>
            </tr>
          </thead>
          <tbody>
            {sorting.rows.map((document) => (
              <tr key={document.id}>
                <td>
                  <FontAwesomeIcon icon={KIND_ICON[document.kind]} fixedWidth aria-hidden="true" />{' '}
                  {document.title}
                  <small className="muted doc-note">{meta(document)}</small>
                </td>
                {showCommunity && <td>{document.zev_name}</td>}
                <td>{formatShortDate(document.delivered_at.slice(0, 10), settings)}</td>
                {showAmount && <td className="numeric"><AmountCell document={document} currency={false} /></td>}
                {showStatus && <td><StatusCell document={document} /></td>}
                <td>{downloadButton(document, true)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ul className="doc-cards">
        {sorting.rows.map((document) => (
          <li key={document.id} className="doc-card">
            <div className="doc-card-head">
              <strong><FontAwesomeIcon icon={KIND_ICON[document.kind]} fixedWidth aria-hidden="true" /> {document.title}</strong>
              {showAmount && <span className="doc-card-amount"><AmountCell document={document} /></span>}
            </div>
            <p className="muted doc-card-meta">
              {[
                meta(document),
                t('inbox.deliveredOn', { date: formatShortDate(document.delivered_at.slice(0, 10), settings) }),
                showCommunity ? document.zev_name : null,
              ].filter(Boolean).join(' · ')}
            </p>
            {hasStatus(document) && <div><StatusCell document={document} /></div>}
            {downloadButton(document, false)}
          </li>
        ))}
      </ul>
    </section>
  )
}
