import { SortableHeader } from '../../components/tableSorting'
import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { todayBusinessIso } from '../../lib/dates'
import type { AppSettings, MeteringPoint, MeteringPointAssignment } from '../../types/api'
import { MeteringPointRow, type ConfirmOptions } from './MeteringPointRow'
import { MeteringPointTypeLegend } from './MeteringPointTypeLegend'
import type { MeteringPointSelection } from './useMeteringPointBulk'
import type { BuildingGroup, MeteringPointHealth, MeteringPointSort, MeteringPointSortColumn } from './useMeteringPointForms'

type MeteringPointsListProps = {
  meteringPoints: MeteringPoint[]
  selection?: MeteringPointSelection
  sort?: MeteringPointSort
  onChangeSort?: (sort: MeteringPointSort) => void
  assignmentsByMeteringPoint: Map<string, MeteringPointAssignment[]>
  participantNameById: Map<string, string>
  healthByMeteringPoint: Map<string, MeteringPointHealth>
  /** Empty for a role that has no assignment data loaded (see the hook) — never render a false positive from a missing entry. */
  holderLessByMeteringPoint: Map<string, boolean>
  settings: AppSettings
  assignmentsAvailable: boolean
  isManagedScope: boolean
  /** The meters grouped by building, each group headed by `renderGroupHeader`; without them (a role that has no buildings) one plain list. */
  groups?: BuildingGroup[] | null
  renderGroupHeader?: (group: BuildingGroup) => ReactNode
  /** A viewer reads only (#761): no edit, assign, delete. */
  readOnly?: boolean
  canDeleteData: boolean
  deleteMeteringPointPending: boolean
  deleteAssignmentPending: boolean
  dialogLoading: boolean
  confirm: (options: ConfirmOptions) => void
  onOpenCreateAssignModal: (meteringPointId: string) => void
  onOpenEditMeteringPoint: (point: MeteringPoint) => void
  onOpenDeleteDataModal: (point: MeteringPoint) => void
  onOpenEditAssignment: (assignment: MeteringPointAssignment) => void
  onDeleteMeteringPoint: (id: string) => void
  onDeleteAssignment: (id: string) => void
  /** Opens the live dialog of a point a manager can set live data up on; `undefined` where there is none. */
  /** Opens the roof planes of a producing point (the forecast needs them); `undefined` while live data is off. */
  onOpenPlanes?: (point: MeteringPoint) => void
}

export function MeteringPointsList({
  meteringPoints,
  selection,
  sort,
  onChangeSort,
  assignmentsByMeteringPoint,
  participantNameById,
  healthByMeteringPoint,
  holderLessByMeteringPoint,
  settings,
  assignmentsAvailable,
  isManagedScope,
  groups = null,
  renderGroupHeader,
  readOnly = false,
  canDeleteData,
  deleteMeteringPointPending,
  deleteAssignmentPending,
  dialogLoading,
  confirm,
  onOpenCreateAssignModal,
  onOpenEditMeteringPoint,
  onOpenDeleteDataModal,
  onOpenEditAssignment,
  onDeleteMeteringPoint,
  onDeleteAssignment,
  onOpenPlanes,
}: MeteringPointsListProps) {
  const { t } = useTranslation()
  const todayIso = todayBusinessIso()
  const [expandedIds, setExpandedIds] = useState<Set<string>>(() => new Set())

  const renderRow = (point: MeteringPoint) => (
    <MeteringPointRow
      key={point.id}
      point={point}
      selection={selection}
      assignments={assignmentsByMeteringPoint.get(point.id) ?? []}
      participantNameById={participantNameById}
      settings={settings}
      todayIso={todayIso}
      health={healthByMeteringPoint.get(point.id) ?? 'unknown'}
      holderLess={holderLessByMeteringPoint.get(point.id) ?? false}
      assignmentsAvailable={assignmentsAvailable}
      isManagedScope={isManagedScope}
      readOnly={readOnly}
      canDeleteData={canDeleteData}
      expanded={expandedIds.has(point.id)}
      onToggle={() => setExpandedIds((current) => {
        const next = new Set(current)
        if (!next.delete(point.id)) next.add(point.id)
        return next
      })}
      deleteMeteringPointPending={deleteMeteringPointPending}
      deleteAssignmentPending={deleteAssignmentPending}
      dialogLoading={dialogLoading}
      confirm={confirm}
      onOpenCreateAssignModal={onOpenCreateAssignModal}
      onOpenEditMeteringPoint={onOpenEditMeteringPoint}
      onOpenDeleteDataModal={onOpenDeleteDataModal}
      onOpenEditAssignment={onOpenEditAssignment}
      onDeleteMeteringPoint={onDeleteMeteringPoint}
      onDeleteAssignment={onDeleteAssignment}
      onOpenPlanes={onOpenPlanes && point.meter_type !== 'consumption' ? onOpenPlanes : undefined}
    />
  )

  const sheetClass = `metering-sheet${isManagedScope ? ' metering-sheet-holders' : ''}`
  const sortHeader = (column: MeteringPointSortColumn, count: number) => ({
    direction: sort === column ? 'asc' as const : sort === `-${column}` ? 'desc' as const : false as const,
    onSort: count > 1 && onChangeSort ? () => onChangeSort(sort === column ? `-${column}` : column) : undefined,
  })
  const renderTable = (points: MeteringPoint[], buildingId?: string) => (
    <table className="metering-point-list" role="table"
      aria-labelledby={buildingId ? `metering-building-${buildingId}` : undefined}
      aria-label={buildingId ? undefined : t('pages.meteringPoints.title')}
    >
      <thead role="rowgroup">
        <tr className="metering-point-columns" role="row">
          <SortableHeader {...sortHeader('meter_id', points.length)} scope="col" role="columnheader">{t('pages.meteringPoints.columns.meter')}</SortableHeader>
          {isManagedScope && <SortableHeader {...sortHeader('holder', points.length)} scope="col" role="columnheader">{t('pages.meteringPoints.columns.holder')}</SortableHeader>}
          <SortableHeader {...sortHeader('last_reading', points.length)} scope="col" role="columnheader">{t('pages.meteringPoints.columns.lastReading')}</SortableHeader>
          <th scope="col" role="columnheader"><span className="visually-hidden">{t('pages.meteringPoints.columns.actions')}</span></th>
        </tr>
      </thead>
      {points.map(renderRow)}
    </table>
  )

  if (groups && renderGroupHeader) {
    return (
      <div className="building-groups issue-scope">
        {groups.map((group) => (
          <section key={group.building.id} className={`building-group ${sheetClass}`}>
            {renderGroupHeader(group)}
            {group.points.length === 0 ? (
              <p className="muted building-group-empty">{t('pages.meteringPoints.buildings.emptyGroup')}</p>
            ) : (
              renderTable(group.points, group.building.id)
            )}
          </section>
        ))}
        <MeteringPointTypeLegend meteringPoints={meteringPoints} />
      </div>
    )
  }

  return (
    <div className="building-groups issue-scope">
      <div className={sheetClass}>
        {renderTable(meteringPoints)}
      </div>
      <MeteringPointTypeLegend meteringPoints={meteringPoints} />
    </div>
  )
}
