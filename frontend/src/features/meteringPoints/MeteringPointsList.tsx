import type { ReactNode } from 'react'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faPen, faTrash } from '@fortawesome/free-solid-svg-icons'
import { useTranslation } from 'react-i18next'
import { IconActionButton } from '../../components/IconActionButton'
import { SortableHeader } from '../../components/tableSorting'
import { formatShortDate } from '../../lib/appSettings'
import { todayBusinessIso } from '../../lib/dates'
import type { AppSettings, MeteringPoint, MeteringPointAssignment } from '../../types/api'
import { MeteringAssignmentHistory, useAssignmentHistory } from './MeteringAssignmentHistory'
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
  const { point: selected, ended, open, close, splitRef, listRef, titleRef, wide, listHidden } = useAssignmentHistory(
    meteringPoints, assignmentsByMeteringPoint, todayIso, isManagedScope && assignmentsAvailable && !selection,
  )
  const nameOf = (assignment: MeteringPointAssignment) => participantNameById.get(assignment.participant) ?? assignment.participant

  const canEditAssignment = (assignment: MeteringPointAssignment) =>
    isManagedScope && !readOnly && assignmentsAvailable && !selection && !assignment.participant_anonymized_at

  function confirmRemoveAssignment(point: MeteringPoint, assignment: MeteringPointAssignment) {
    confirm({
      title: t('pages.meteringPoints.removeAssignTitle'),
      message: t('pages.meteringPoints.removeAssignMessage', {
        name: nameOf(assignment),
        meterId: point.meter_id,
        from: formatShortDate(assignment.valid_from, settings),
        to: assignment.valid_to ? formatShortDate(assignment.valid_to, settings) : t('pages.meteringPoints.openEnded'),
      }),
      confirmText: t('pages.meteringPoints.removeAssignConfirm'),
      isDangerous: true,
      onConfirm: () => onDeleteAssignment(assignment.id),
    })
  }

  function assignmentActions(point: MeteringPoint, assignment: MeteringPointAssignment) {
    if (!canEditAssignment(assignment)) return null
    return (
      <div className="metering-assignment-actions">
        <IconActionButton label={t('common.editNamed', { name: nameOf(assignment) })} onClick={() => onOpenEditAssignment(assignment)}>
          <FontAwesomeIcon icon={faPen} fixedWidth />
        </IconActionButton>
        <IconActionButton
          label={t('pages.meteringPoints.removeAssignmentFor', { name: nameOf(assignment) })}
          danger
          disabled={deleteAssignmentPending || dialogLoading}
          onClick={() => confirmRemoveAssignment(point, assignment)}
        >
          <FontAwesomeIcon icon={faTrash} fixedWidth />
        </IconActionButton>
      </div>
    )
  }

  const renderRow = (point: MeteringPoint) => (
    <MeteringPointRow
      key={point.id}
      point={point}
      selection={selection}
      assignments={assignmentsByMeteringPoint.get(point.id) ?? []}
      nameOf={nameOf}
      settings={settings}
      todayIso={todayIso}
      health={healthByMeteringPoint.get(point.id) ?? 'unknown'}
      holderLess={holderLessByMeteringPoint.get(point.id) ?? false}
      assignmentsAvailable={assignmentsAvailable}
      isManagedScope={isManagedScope}
      readOnly={readOnly}
      canDeleteData={canDeleteData}
      historyOpen={selected?.id === point.id}
      onHistory={() => selected?.id === point.id ? close() : open(point.id)}
      canEditAssignment={canEditAssignment}
      renderAssignmentActions={assignment => assignmentActions(point, assignment)}
      deleteMeteringPointPending={deleteMeteringPointPending}
      deleteAssignmentPending={deleteAssignmentPending}
      dialogLoading={dialogLoading}
      confirm={confirm}
      onOpenCreateAssignModal={onOpenCreateAssignModal}
      onOpenEditMeteringPoint={onOpenEditMeteringPoint}
      onOpenDeleteDataModal={onOpenDeleteDataModal}
      onOpenEditAssignment={onOpenEditAssignment}
      onDeleteMeteringPoint={onDeleteMeteringPoint}
      onRemoveAssignment={assignment => confirmRemoveAssignment(point, assignment)}
      onOpenPlanes={onOpenPlanes && point.meter_type !== 'consumption' ? onOpenPlanes : undefined}
    />
  )

  const sheetClass = `metering-sheet${isManagedScope ? ' metering-sheet-holders' : ''}`
  const sortHeader = (column: MeteringPointSortColumn, count: number) => ({
    direction: sort === column ? 'asc' as const : sort === `-${column}` ? 'desc' as const : false as const,
    onSort: count > 1 && onChangeSort ? () => onChangeSort(sort === column ? `-${column}` : column) : undefined,
  })
  const renderTable = (points: MeteringPoint[], buildingId?: string) => (
    <table className="metering-point-list" role="table" tabIndex={-1}
      aria-labelledby={buildingId ? `metering-building-${buildingId}` : undefined}
      aria-label={buildingId ? undefined : t('pages.meteringPoints.title')}
    >
      <thead role="rowgroup">
        <tr className="metering-point-columns" role="row">
          <SortableHeader {...sortHeader('meter_id', points.length)} scope="col" role="columnheader">{t('pages.meteringPoints.columns.meter')}</SortableHeader>
          {isManagedScope && <SortableHeader {...sortHeader('holder', points.length)} scope="col" role="columnheader">{t('pages.meteringPoints.columns.holder')}</SortableHeader>}
          {isManagedScope && <th scope="col" role="columnheader">{t('pages.meteringPoints.columns.validity')}</th>}
          <SortableHeader {...sortHeader('last_reading', points.length)} className="metering-point-last" scope="col" role="columnheader">{t('pages.meteringPoints.columns.lastReading')}</SortableHeader>
          <th scope="col" role="columnheader" className="metering-point-first">{t('pages.meteringPoints.columns.firstReading')}</th>
          <th scope="col" role="columnheader" className="metering-point-quality">{t('pages.meteringPoints.columns.dataQuality')}</th>
          <th scope="col" role="columnheader" className="metering-point-actions"><span className="visually-hidden">{t('pages.meteringPoints.columns.actions')}</span></th>
        </tr>
      </thead>
      {points.map(renderRow)}
    </table>
  )

  return (
    <div
      className="detail-split metering-split"
      ref={splitRef}
      data-layout={wide ? 'wide' : 'narrow'}
      data-pane={selected ? 'open' : 'closed'}
    >
      <div className="detail-split-list building-groups issue-scope" hidden={listHidden} ref={listRef}>
        {groups && renderGroupHeader ? groups.map(group => (
          <section key={group.building.id} className={`building-group ${sheetClass}`}>
            {renderGroupHeader(group)}
            {group.points.length === 0 ? (
              <p className="muted building-group-empty">{t('pages.meteringPoints.buildings.emptyGroup')}</p>
            ) : (
              renderTable(group.points, group.building.id)
            )}
          </section>
        )) : (
          <div className={sheetClass}>{renderTable(meteringPoints)}</div>
        )}
        <MeteringPointTypeLegend meteringPoints={meteringPoints} />
      </div>
      {selected && (
        <MeteringAssignmentHistory
          key={selected.id}
          point={selected}
          assignments={ended}
          nameOf={nameOf}
          renderActions={assignment => assignmentActions(selected, assignment)}
          settings={settings}
          titleRef={titleRef}
          onClose={close}
        />
      )}
    </div>
  )
}
