import { useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { FilterTabs, hasFilterTabControls } from '../../components/FilterTabs'
import { FilterSummary, NoMatches } from '../../components/ListFilterFeedback'
import { SearchInput } from '../../components/SearchInput'
import { Toolbar } from '../../components/Toolbar'
import type { InvoiceRowCounts, InvoiceRowFilter } from './invoiceRowFilters'

type InvoiceRowToolbarProps = {
  counts: InvoiceRowCounts
  activeFilter: InvoiceRowFilter
  onFilterChange: (filter: InvoiceRowFilter) => void
  searchTerm: string
  onSearchTermChange: (value: string) => void
  shown: number | null
  hasSearchMatches: boolean
  hasBatchActions: boolean
}

/** All rows first, then the workflow stages, then the rows needing attention. */
const SEGMENTS: Array<{ filter: InvoiceRowFilter; count: keyof InvoiceRowCounts; labelKey: string }> = [
  { filter: null, count: 'all', labelKey: 'pages.invoices.filters.all' },
  { filter: 'drafts', count: 'drafts', labelKey: 'pages.invoices.filters.drafts' },
  { filter: 'approved', count: 'approved', labelKey: 'pages.invoices.filters.approved' },
  { filter: 'sent', count: 'sent', labelKey: 'pages.invoices.filters.sent' },
  { filter: 'issues', count: 'issues', labelKey: 'pages.invoices.filters.issues' },
]

export function InvoiceRowToolbar({
  counts, activeFilter, onFilterChange, searchTerm, onSearchTermChange,
  shown, hasSearchMatches, hasBatchActions,
}: InvoiceRowToolbarProps) {
  const { t } = useTranslation()
  const searchRef = useRef<HTMLInputElement>(null)
  // Keep the input editable if a refresh shrinks the period mid-query.
  const showSearch = counts.all > 1 || searchTerm !== ''
  const tabs = SEGMENTS.map(({ filter, count, labelKey }) => ({
    value: filter,
    label: t(labelKey),
    count: counts[count],
    attention: filter === 'issues',
  }))
  if (!showSearch && !hasFilterTabControls(tabs, activeFilter)) return null

  function changeSearch(value: string) {
    if (!value && counts.all <= 1) document.getElementById('main-content')?.focus()
    onSearchTermChange(value)
  }

  function clearFilters() {
    onFilterChange(null)
    changeSearch('')
    if (counts.all > 1) searchRef.current?.focus()
  }

  return (
    <section className="page-toolbar">
      <Toolbar>
        <div className="list-filters">
          <FilterTabs label={t('pages.invoices.filters.label')} tabs={tabs} value={activeFilter} onChange={onFilterChange} />
          {showSearch && (
            <SearchInput
              ref={searchRef}
              value={searchTerm}
              onChange={event => changeSearch(event.target.value)}
              placeholder={t('pages.invoices.filters.searchPlaceholder')}
              aria-label={t('pages.invoices.filters.search')}
            />
          )}
        </div>
      </Toolbar>
      <FilterSummary
        countKey="pages.invoices.filters.showing"
        noteKey={hasBatchActions ? 'pages.invoices.filters.batchScope' : undefined}
        shown={shown}
        total={counts.all}
        clearLabelKey="pages.invoices.filters.clear"
        onClear={clearFilters}
      />
      {shown === 0 && (
        <NoMatches
          titleKey="pages.invoices.filters.noMatches"
          showMatches={hasSearchMatches ? {
            labelKey: 'pages.invoices.filters.showMatches',
            onClick: () => {
              onFilterChange(null)
              searchRef.current?.focus()
            },
          } : undefined}
          clearLabelKey="pages.invoices.filters.clear"
          onClear={clearFilters}
        />
      )}
    </section>
  )
}
