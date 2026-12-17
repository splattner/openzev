import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faBuilding, faDownload, faPlus, faToggleOff, faToggleOn, faXmark } from '@fortawesome/free-solid-svg-icons'
import type { Ref } from 'react'
import { useTranslation } from 'react-i18next'
import { FilterTabs, type FilterTab } from '../../components/FilterTabs'
import { IconActionButton } from '../../components/IconActionButton'
import { Notice } from '../../components/Notice'
import { SearchInput } from '../../components/SearchInput'
import { Toolbar } from '../../components/Toolbar'
import { METER_TYPE_OPTIONS } from '../../lib/options'
import type { Building, MeteringPoint } from '../../types/api'
import type { InventoryExport } from './useMeteringPointExport'
import type { MeteringPointBulk } from './useMeteringPointBulk'
import type {
  MeteringPointBuildingFilter,
  MeteringPointSort,
  MeteringPointTypeFilter,
  MeteringPointView,
} from './useMeteringPointForms'

type MeteringPointsToolbarProps = {
  isManagedScope: boolean
  canCreate: boolean
  totalCount: number
  filteredCount: number
  activeCount: number
  inactiveCount: number
  unassignedCount: number
  needsAttentionCount: number
  searchTerm: string
  searchRef?: Ref<HTMLInputElement>
  view: MeteringPointView
  sort?: MeteringPointSort
  typeFilter: MeteringPointTypeFilter
  /** Metering points per type, across the whole list. */
  typeCounts: Partial<Record<MeteringPoint['meter_type'], number>>
  /** The ZEV's buildings; the filter shows only when there is more than one (#890). */
  buildings?: Building[]
  buildingFilter?: MeteringPointBuildingFilter
  onChangeBuildingFilter?: (value: MeteringPointBuildingFilter) => void
  onChangeSearchTerm: (value: string) => void
  onChangeView: (value: MeteringPointView) => void
  onChangeSort: (value: MeteringPointSort) => void
  onChangeTypeFilter: (value: MeteringPointTypeFilter) => void
  onOpenCreateModal: () => void
  /** Managers: add a building (secondary action next to adding a metering point). */
  onOpenCreateBuildingModal?: () => void
  bulk?: MeteringPointBulk
  inventoryExport?: InventoryExport
}

const SORT_OPTIONS: Array<{ value: MeteringPointSort; labelKey: string }> = [
  { value: 'meter_id', labelKey: 'pages.meteringPoints.sort.meterId' },
  { value: 'holder', labelKey: 'pages.meteringPoints.columns.holder' },
  { value: 'location', labelKey: 'pages.meteringPoints.sort.location' },
  { value: 'last_reading', labelKey: 'pages.meteringPoints.columns.lastReading' },
]

export function MeteringPointsToolbar({
  isManagedScope,
  canCreate,
  totalCount,
  filteredCount,
  activeCount,
  inactiveCount,
  unassignedCount,
  needsAttentionCount,
  searchTerm,
  searchRef,
  view,
  sort = 'meter_id',
  typeFilter,
  typeCounts,
  buildings = [],
  buildingFilter = 'all',
  onChangeBuildingFilter,
  onChangeSearchTerm,
  onChangeView,
  onChangeSort,
  onChangeTypeFilter,
  onOpenCreateModal,
  onOpenCreateBuildingModal,
  bulk,
  inventoryExport,
}: MeteringPointsToolbarProps) {
  const { t } = useTranslation()
  const selectionStatus = bulk?.isPending
    ? t('common.processing')
    : bulk?.selected.size ? t('pages.meteringPoints.bulk.selected', { count: bulk.selected.size }) : null
  // Assignments are a manager's concern: participants only see their own meters.
  const tabs: Array<FilterTab<MeteringPointView>> = [
    { value: 'all', label: t('pages.meteringPoints.summary.total'), count: totalCount },
    { value: 'active', label: t('pages.meteringPoints.summary.active'), count: activeCount },
    { value: 'inactive', label: t('pages.meteringPoints.summary.inactive'), count: inactiveCount },
    { value: 'attention', label: t('common.needsAttention'), count: needsAttentionCount, attention: true },
    ...(isManagedScope
      ? [{ value: 'unassigned' as const, label: t('pages.meteringPoints.summary.unassigned'), count: unassignedCount }]
      : []),
  ]
  const typeTabs: Array<FilterTab<MeteringPointTypeFilter>> = [
    { value: 'all', label: t('pages.meteringPoints.filters.allTypes'), count: totalCount },
    ...METER_TYPE_OPTIONS.map((option) => ({ value: option.value, label: t(option.labelKey), count: typeCounts[option.value] ?? 0 })),
  ]
  // A list of one type has nothing to narrow by type.
  const showTypeTabs = typeFilter !== 'all' || typeTabs.filter((tab) => tab.value !== 'all' && tab.count > 0).length > 1

  return (
    <section className="page-toolbar metering-toolbar">
      <Toolbar
        actions={
          canCreate ? (
            <div className="actions-row actions-row-wrap">
              {onOpenCreateBuildingModal && (
                <button className="button button-secondary" type="button" onClick={onOpenCreateBuildingModal}>
                  <FontAwesomeIcon icon={faBuilding} fixedWidth />
                  {t('pages.meteringPoints.buildings.add')}
                </button>
              )}
              <button className="button button-primary" type="button" onClick={onOpenCreateModal}>
                <FontAwesomeIcon icon={faPlus} fixedWidth />
                {t('pages.meteringPoints.newMeteringPoint')}
              </button>
            </div>
          ) : null
        }
      >
        <FilterTabs label={t('pages.meteringPoints.summaryLabel')} tabs={tabs} value={view} onChange={onChangeView} />
      </Toolbar>

      {totalCount > 0 && <div className="list-filters">
        <SearchInput
          ref={searchRef}
          value={searchTerm}
          onChange={(event) => onChangeSearchTerm(event.target.value)}
          placeholder={t('pages.meteringPoints.filters.searchPlaceholder')}
          aria-label={t('pages.meteringPoints.filters.search')}
        />
        {showTypeTabs && (
          <FilterTabs label={t('pages.meteringPoints.filters.type')} tabs={typeTabs} value={typeFilter} onChange={onChangeTypeFilter} />
        )}
        {filteredCount > 1 && (
          <select
            value={sort}
            onChange={(event) => onChangeSort(event.target.value as MeteringPointSort)}
            aria-label={t('pages.meteringPoints.sort.label')}
          >
            {SORT_OPTIONS.filter(option => isManagedScope || option.value !== 'holder').flatMap((option) => [
              <option key={option.value} value={option.value}>{t(option.labelKey)} ↑</option>,
              <option key={`-${option.value}`} value={`-${option.value}`}>{t(option.labelKey)} ↓</option>,
            ])}
          </select>
        )}
        {buildings.length > 1 && onChangeBuildingFilter && (
          <select
            value={buildingFilter}
            onChange={(event) => onChangeBuildingFilter(event.target.value)}
            aria-label={t('pages.meteringPoints.filters.building')}
          >
            <option value="all">{t('pages.meteringPoints.filters.allBuildings')}</option>
            {buildings.map((building) => (
              <option key={building.id} value={building.id}>{building.name}</option>
            ))}
          </select>
        )}
      </div>}

      {bulk && inventoryExport && (
        <Toolbar actions={(
          <button
            className="button button-secondary button-compact"
            type="button"
            disabled={bulk.isPending || inventoryExport.status !== 'ready'}
            aria-busy={inventoryExport.status === 'loading'}
            onClick={inventoryExport.status === 'ready' ? inventoryExport.download : undefined}
          >
            <FontAwesomeIcon icon={faDownload} fixedWidth />
            {t('pages.meteringPoints.bulk.export')}
            {inventoryExport.status === 'loading' && <span role="status">{t('common.loading')}</span>}
          </button>
        )}>
          <div className="actions-row actions-row-wrap">
            <label className="checkbox-row">
              <input
                type="checkbox"
                className="metering-point-select"
                checked={bulk.allSelected}
                ref={input => { if (input) input.indeterminate = !bulk.allSelected && bulk.selected.size > 0 }}
                disabled={bulk.isPending}
                onChange={bulk.toggleAll}
              />
              {t('pages.meteringPoints.bulk.selectAll')}
            </label>
            <span role="status" className="muted">{selectionStatus}</span>
            {bulk.canActivate && (
              <button type="button" className="button button-secondary button-compact" disabled={bulk.isPending} onClick={() => bulk.confirmChange(true)}>
                <FontAwesomeIcon icon={faToggleOn} fixedWidth />
                {t('pages.meteringPoints.bulk.activate')}
              </button>
            )}
            {bulk.canDeactivate && (
              <button type="button" className="button button-secondary button-compact" disabled={bulk.isPending} onClick={() => bulk.confirmChange(false)}>
                <FontAwesomeIcon icon={faToggleOff} fixedWidth />
                {t('pages.meteringPoints.bulk.deactivate')}
              </button>
            )}
          </div>
        </Toolbar>
      )}
      {inventoryExport?.status === 'unavailable' && inventoryExport.retry && (
        <Notice tone="warning" onRetry={inventoryExport.retry}>
          {t('pages.meteringPoints.bulk.exportUnavailable')}
        </Notice>
      )}
      {bulk?.failure && (
        <Notice tone="error" actions={
          <IconActionButton label={t('common.close')} onClick={bulk.dismissFailure}>
            <FontAwesomeIcon icon={faXmark} fixedWidth />
          </IconActionButton>
        }>
          <span className="metering-bulk-failure">
            {t('pages.meteringPoints.bulk.failed', {
              updated: bulk.failure.total - bulk.failure.meters.length,
              total: bulk.failure.total,
              meters: bulk.failure.meters.join(', '),
            })}
          </span>
        </Notice>
      )}
    </section>
  )
}
