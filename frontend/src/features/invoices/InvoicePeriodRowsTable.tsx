import { ResponsiveTableHead, ResponsiveTableSheet, SortableHeader, useTableSorting } from '../../components/tableSorting'
import { useTranslation } from 'react-i18next'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faSpinner } from '@fortawesome/free-solid-svg-icons'
import type { ActionMenuItem } from '../../components/ActionMenu'
import { InvoiceAmount, InvoiceLink, InvoiceRowActions, InvoiceTotal } from '../../components/InvoicePresentation'
import { formatShortDate, useAppSettings } from '../../lib/appSettings'
import { InvoiceProgressLegend, InvoiceRowProgress } from './InvoiceRowProgress'
import { parseChf } from '../../lib/numbers'
import { meteringGapDays } from '../../lib/meteringLabels'
import { invoiceStepReasonText } from './invoiceRowText'
import { invoiceRowIssues, invoiceRowProgress, liveInvoice, type InvoiceRowWork } from './invoiceRowState'
import type { InvoicePeriodParticipantRow } from '../../types/api'

type InvoicePeriodRowsTableProps = {
  rows: InvoicePeriodParticipantRow[]
  period: { period_start: string; period_end: string }
  getPrimaryRowAction: (row: InvoicePeriodParticipantRow) => ActionMenuItem | null
  getRowMenuItems: (row: InvoicePeriodParticipantRow) => ActionMenuItem[]
  /** Locally pending invoice, PDF or email work. */
  getRowWork: (row: InvoicePeriodParticipantRow) => InvoiceRowWork
  /** Repeated parties across the unfiltered period; their rows show meter locations. */
  repeatedPartyIds: ReadonlySet<string>
}

/** Period invoice rows; narrow containers render cards. */
export function InvoicePeriodRowsTable({
  rows,
  period,
  getPrimaryRowAction,
  getRowMenuItems,
  getRowWork,
  repeatedPartyIds,
}: InvoicePeriodRowsTableProps) {
  const { t } = useTranslation()
  const { settings } = useAppSettings()

  const sorting = useTableSorting(rows, {
    participant: row => row.participant_name,
    progress: row => invoiceRowProgress(row, getRowWork(row))?.filter(step => step.state === 'done').length,
    amount: row => parseChf(liveInvoice(row)?.total_chf),
  })
  // Preserve the order while a search temporarily excludes every row.
  if (!rows.length) return null

  const labels = {
    participant: t('pages.invoices.col.participant'),
    progress: t('pages.invoices.col.progress'),
    amount: t('pages.invoices.col.amount'),
  }
  return (
    <>
      <ResponsiveTableSheet sort={sorting.cardSort(labels)}>
        {/* Explicit roles keep table semantics when narrow containers turn
            the table into cards with display: block. */}
        <table role="table" tabIndex={-1}>
          <ResponsiveTableHead role="rowgroup">
            <tr role="row">
              <SortableHeader {...sorting.header('participant')} role="columnheader" scope="col">{labels.participant}</SortableHeader>
              <SortableHeader {...sorting.header('progress')} role="columnheader" scope="col">{labels.progress}</SortableHeader>
              <SortableHeader {...sorting.header('amount')} role="columnheader" scope="col" className="numeric">{labels.amount}</SortableHeader>
              <th role="columnheader" scope="col" className="invoice-actions-cell">{t('pages.invoices.col.actions')}</th>
            </tr>
          </ResponsiveTableHead>
          <tbody role="rowgroup">
            {sorting.rows.map((row) => {
              const invoice = row.invoice
              const live = liveInvoice(row)
              const work = getRowWork(row)
              const issues = invoiceRowIssues(row, work).filter((issue) => issue !== 'correction')
              const missingMeters = row.missing_meter_details?.length
                ? row.missing_meter_details.map((item) => ({
                    id: item.meter_id,
                    text: `${item.meter_id} (${meteringGapDays(t, item.missing_days, item.partial_days)})`,
                  }))
                : row.missing_meter_ids.map((meterId) => ({ id: meterId, text: meterId }))
              // A move in or out inside the period explains a short bill.
              const joined = row.participant_valid_from && row.participant_valid_from > period.period_start
                ? row.participant_valid_from : null
              const left = row.participant_valid_to && row.participant_valid_to < period.period_end
                ? row.participant_valid_to : null

              const locations = repeatedPartyIds.has(row.party_id) ? row.metering_point_labels : []

              return (
                <tr key={row.participant_id} role="row">
                  <td role="cell" className="invoice-row-who">
                    <span className="invoice-row-name">
                      <strong>{row.participant_name}</strong>
                      {row.participant_kind === 'organisation' && (
                        <span className="muted">{t('pages.participants.kind.organisation')}</span>
                      )}
                      {row.participant_name_addition && (
                        <span className="muted">{row.participant_name_addition}</span>
                      )}
                    </span>
                    <span className="invoice-row-meta">
                      {invoice ? (
                        <span>
                          <InvoiceLink invoice={invoice} from="/billing/invoices" period={period} />
                          {!live && ` (${t('invoice.status.cancelled')})`}
                        </span>
                      ) : null}
                      {/* A correction or a cancel-and-regenerate leaves the earlier invoice behind. */}
                      {invoice?.replaces?.length ? (
                        <span>
                          {t('pages.invoices.row.replaces')}{' '}
                          <InvoiceLink invoice={invoice.replaces[0]} from="/billing/invoices" period={period} />
                          {` (${t('invoice.status.cancelled')})`}
                          {invoice.replaces.length > 1 && ` ${t('pages.invoices.row.moreReplaced', { count: invoice.replaces.length - 1 })}`}
                        </span>
                      ) : null}
                      {work.generating ? (
                        <span className="invoice-row-pending">
                          <FontAwesomeIcon icon={faSpinner} spin fixedWidth aria-hidden="true" />
                          {t('pages.invoices.progress.reasons.generating')}
                        </span>
                      ) : !invoice && row.generation_eligibility?.state !== 'covered' ? (
                        <span>{t('pages.invoices.notCreated')}</span>
                      ) : null}
                      {locations.length > 0 && <span>{locations.join(', ')}</span>}
                      {joined && <span>{t('pages.invoices.row.joined', { date: formatShortDate(joined, settings) })}</span>}
                      {left && <span>{t('pages.invoices.row.left', { date: formatShortDate(left, settings) })}</span>}
                    </span>
                    {issues.length > 0 && (
                      <span className="invoice-row-issues">
                        {issues.map((issue) => (
                          <span key={issue} title={issue === 'pdf' ? t('pages.invoices.pdfFailedHint') : undefined}>
                            {invoiceStepReasonText(t, issue, row)}
                          </span>
                        ))}
                      </span>
                    )}
                    {missingMeters.length > 0 && (
                      <div className="metering-missing-list muted">
                        {missingMeters.map((meter) => <p className="m-0" key={meter.id}>{meter.text}</p>)}
                      </div>
                    )}
                  </td>
                  <td role="cell" className="invoice-row-progress">
                    <InvoiceRowProgress row={row} period={period} work={work} />
                  </td>
                  <td role="cell" className="numeric invoice-row-total">
                    {live ? <InvoiceTotal invoice={live} /> : <InvoiceAmount value={null} />}
                  </td>
                  <td role="cell" className="invoice-actions-cell">
                    <InvoiceRowActions primary={getPrimaryRowAction(row)} menuItems={getRowMenuItems(row)} />
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </ResponsiveTableSheet>
      {rows.some(row => invoiceRowProgress(row) !== null) && <InvoiceProgressLegend />}
    </>
  )
}
