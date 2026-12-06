import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { FilterTabs, hasFilterTabControls } from '../../components/FilterTabs'
import { Toolbar } from '../../components/Toolbar'
import type { InvoiceRowCounts, InvoiceRowFilter } from './invoiceRowFilters'

type InvoiceRowFilterTabsProps = {
  counts: InvoiceRowCounts
  /** The filter the list currently shows; `null` is the whole period. */
  activeFilter: InvoiceRowFilter
  onFilterChange: (filter: InvoiceRowFilter) => void
  summary?: ReactNode
}

/** All rows first, then the workflow stages, then the rows needing attention. */
const SEGMENTS: Array<{ filter: InvoiceRowFilter; count: keyof InvoiceRowCounts; labelKey: string }> = [
  { filter: null, count: 'all', labelKey: 'pages.invoices.filters.all' },
  { filter: 'drafts', count: 'drafts', labelKey: 'pages.invoices.filters.drafts' },
  { filter: 'approved', count: 'approved', labelKey: 'pages.invoices.filters.approved' },
  { filter: 'sent', count: 'sent', labelKey: 'pages.invoices.filters.sent' },
  { filter: 'issues', count: 'issues', labelKey: 'pages.invoices.filters.issues' },
]

/** Counts stay period-wide. */
export function InvoiceRowFilterTabs({ counts, activeFilter, onFilterChange, summary }: InvoiceRowFilterTabsProps) {
  const { t } = useTranslation()
  const tabs = SEGMENTS.map(({ filter, count, labelKey }) => ({
    value: filter,
    label: t(labelKey),
    count: counts[count],
    attention: filter === 'issues',
  }))
  if (!summary && !hasFilterTabControls(tabs, activeFilter)) return null
  return (
    <section className="page-toolbar">
      <Toolbar>
        <div className="list-filters">
          <FilterTabs label={t('pages.invoices.filters.label')} tabs={tabs} value={activeFilter} onChange={onFilterChange} />
          {summary}
        </div>
      </Toolbar>
    </section>
  )
}
