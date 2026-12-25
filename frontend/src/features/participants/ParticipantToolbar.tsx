import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faFileImport, faPlus } from '@fortawesome/free-solid-svg-icons'
import type { Ref } from 'react'
import { useTranslation } from 'react-i18next'
import { FilterTabs } from '../../components/FilterTabs'
import { SearchInput } from '../../components/SearchInput'
import { Toolbar } from '../../components/Toolbar'

export type ParticipantReadinessFilter = 'active' | 'attention' | 'noMetering' | 'ended'

type ParticipantToolbarProps = {
  /** Current and upcoming participations, the default view. */
  activeCount: number
  endedCount: number
  warningCount: number
  noMeteringCount: number
  searchTerm: string
  searchRef?: Ref<HTMLInputElement>
  readinessFilter: ParticipantReadinessFilter
  onSearchTermChange: (value: string) => void
  onReadinessFilterChange: (value: ParticipantReadinessFilter) => void
  onOpenCreateModal: () => void
  onOpenImport?: () => void
  readOnly?: boolean
}

export function ParticipantToolbar({
  activeCount,
  endedCount,
  warningCount,
  noMeteringCount,
  searchTerm,
  searchRef,
  readinessFilter,
  onSearchTermChange,
  onReadinessFilterChange,
  onOpenCreateModal,
  onOpenImport,
  readOnly = false,
}: ParticipantToolbarProps) {
  const { t } = useTranslation()

  return (
    <section className="page-toolbar participant-toolbar">
      <Toolbar
        actions={!readOnly ? (
          <>
            {onOpenImport && (
              <button className="button button-secondary" type="button" onClick={onOpenImport}>
                <FontAwesomeIcon icon={faFileImport} fixedWidth />
                {t('pages.participants.csv.action')}
              </button>
            )}
            <button className="button button-primary" type="button" onClick={onOpenCreateModal}>
              <FontAwesomeIcon icon={faPlus} fixedWidth />
              {t('pages.participants.newParticipant')}
            </button>
          </>
        ) : null}
      >
        <div className="list-filters">
          <FilterTabs
            label={t('pages.participants.summaryLabel')}
            tabs={[
              { value: 'active', label: t('pages.participants.summary.active'), count: activeCount },
              { value: 'attention', label: t('common.needsAttention'), count: warningCount, attention: true },
              { value: 'noMetering', label: t('pages.participants.summary.noMetering'), count: noMeteringCount },
              { value: 'ended', label: t('pages.participants.validity.ended'), count: endedCount, distinct: true },
            ]}
            value={readinessFilter}
            onChange={onReadinessFilterChange}
          />
          {/* Nothing else narrows participants, so the search shares the row. */}
          <SearchInput
            ref={searchRef}
            value={searchTerm}
            onChange={(event) => onSearchTermChange(event.target.value)}
            placeholder={t('pages.participants.filters.searchPlaceholder')}
            aria-label={t('pages.participants.filters.search')}
          />
        </div>
      </Toolbar>
    </section>
  )
}
