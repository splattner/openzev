import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faBuilding, faDownload, faEllipsis, faListCheck, faPlus, faToggleOff, faToggleOn, faXmark } from '@fortawesome/free-solid-svg-icons'
import { useCallback, useEffect, useRef, type Ref } from 'react'
import { useTranslation } from 'react-i18next'
import { ActionMenu } from '../../components/ActionMenu'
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

/** Finds the menu trigger again, to return focus once selection ends. */
const INVENTORY_MENU = 'metering-inventory'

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
  const toolbar = useRef<HTMLElement>(null)
  const selectAll = useRef<HTMLInputElement>(null)
  const selecting = !!bulk?.selecting
  useEffect(() => {
    if (selecting) selectAll.current?.focus()
  }, [selecting])
  const cancelSelection = useCallback(() => {
    bulk?.cancelSelection()
    toolbar.current?.querySelector<HTMLElement>(`[data-action-key="${INVENTORY_MENU}"]`)?.focus()
  }, [bulk])
  useEffect(() => {
    if (!bulk?.selecting || bulk.isPending) return
    function onEscape(event: KeyboardEvent) {
      if (event.key !== 'Escape' || event.defaultPrevented || document.querySelector('[aria-modal="true"], [role="menu"]')) return
      if (event.target instanceof HTMLInputElement && event.target.type === 'search' && event.target.value) return
      cancelSelection()
    }
    document.addEventListener('keydown', onEscape)
    return () => document.removeEventListener('keydown', onEscape)
  }, [bulk, cancelSelection])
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
    <section ref={toolbar} className="page-toolbar metering-toolbar">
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
              {bulk && totalCount > 0 && (
                <ActionMenu
                  label={t('pages.meteringPoints.moreActions')}
                  icon={<FontAwesomeIcon icon={faEllipsis} fixedWidth />}
                  iconOnly
                  compact={false}
                  actionKey={INVENTORY_MENU}
                  items={[
                    {
                      key: 'select',
                      label: t('pages.meteringPoints.bulk.start'),
                      icon: <FontAwesomeIcon icon={faListCheck} fixedWidth />,
                      onClick: bulk.startSelection,
                      disabled: bulk.selecting || filteredCount === 0,
                    },
                    {
                      key: 'export',
                      label: t('pages.meteringPoints.bulk.export'),
                      icon: <FontAwesomeIcon icon={faDownload} fixedWidth />,
                      onClick: () => { if (inventoryExport?.status === 'ready') inventoryExport.download() },
                      disabled: bulk.isPending || inventoryExport?.status !== 'ready',
                      hint: inventoryExport?.status === 'loading'
                        ? t('common.loading')
                        : inventoryExport?.status === 'unavailable' ? t('pages.meteringPoints.bulk.exportUnavailable') : undefined,
                    },
                  ]}
                />
              )}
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

      {bulk?.selecting && (
        <Toolbar actions={(
          <button type="button" className="button button-secondary button-compact" disabled={bulk.isPending} onClick={cancelSelection}>
            <FontAwesomeIcon icon={faXmark} fixedWidth />
            {t('common.cancel')}
          </button>
        )}>
          <div className="actions-row actions-row-wrap">
            <label className="checkbox-row">
              <input
                type="checkbox"
                checked={bulk.allSelected}
                ref={input => {
                  selectAll.current = input
                  if (input) input.indeterminate = !bulk.allSelected && bulk.selected.size > 0
                }}
                disabled={bulk.isPending || filteredCount === 0}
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
