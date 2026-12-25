import { ActionTooltip } from '../../components/ActionTooltip'
import { type ReactNode, useMemo } from 'react'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import {
  faBolt,
  faChartLine,
  faClockRotateLeft,
  faDatabase,
  faEllipsis,
  faPen,
  faRightLeft,
  faSolarPanel,
  faTrash,
  faUserPlus,
  type IconDefinition,
} from '@fortawesome/free-solid-svg-icons'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { ActionMenu, type ActionMenuItem } from '../../components/ActionMenu'
import { Badge } from '../../components/Badge'
import { IssueText } from '../../components/IssueText'
import { toggleOnRowClick } from '../../components/RowExpansionButton'
import { formatDateTime, formatShortDate } from '../../lib/appSettings'
import { assignmentStateSortOrder, getAssignmentState } from '../../lib/meteringPoints'
import type { AppSettings, MeteringPoint, MeteringPointAssignment } from '../../types/api'
import type { MeteringPointSelection } from './useMeteringPointBulk'
import { meteringPointNeedsAttention, type MeteringPointHealth } from './useMeteringPointForms'

export type ConfirmOptions = {
  title: string
  message: string
  confirmText: string
  isDangerous: boolean
  onConfirm: () => void | Promise<void>
}

export const METER_TYPE_ICON: Record<MeteringPoint['meter_type'], IconDefinition> = {
  consumption: faBolt,
  production: faSolarPanel,
  bidirectional: faRightLeft,
}

type MeteringPointRowProps = {
  point: MeteringPoint
  selection?: MeteringPointSelection
  assignments: MeteringPointAssignment[]
  nameOf: (assignment: MeteringPointAssignment) => string
  settings: AppSettings
  todayIso: string
  health: MeteringPointHealth
  holderLess: boolean
  assignmentsAvailable: boolean
  isManagedScope: boolean
  readOnly: boolean
  canDeleteData: boolean
  historyOpen: boolean
  onHistory: () => void
  canEditAssignment: (assignment: MeteringPointAssignment) => boolean
  renderAssignmentActions: (assignment: MeteringPointAssignment) => ReactNode
  deleteMeteringPointPending: boolean
  deleteAssignmentPending: boolean
  dialogLoading: boolean
  confirm: (options: ConfirmOptions) => void
  onOpenCreateAssignModal: (meteringPointId: string) => void
  onOpenEditMeteringPoint: (point: MeteringPoint) => void
  onOpenDeleteDataModal: (point: MeteringPoint) => void
  onOpenEditAssignment: (assignment: MeteringPointAssignment) => void
  onDeleteMeteringPoint: (id: string) => void
  onRemoveAssignment: (assignment: MeteringPointAssignment) => void
  /** The roof planes of a producing point, for the production forecast. */
  onOpenPlanes?: (point: MeteringPoint) => void
}

export function MeteringPointRow({
  point,
  selection,
  assignments,
  nameOf,
  settings,
  todayIso,
  health,
  holderLess,
  assignmentsAvailable,
  isManagedScope,
  readOnly,
  canDeleteData,
  historyOpen,
  onHistory,
  canEditAssignment,
  renderAssignmentActions,
  deleteMeteringPointPending,
  deleteAssignmentPending,
  dialogLoading,
  confirm,
  onOpenCreateAssignModal,
  onOpenEditMeteringPoint,
  onOpenDeleteDataModal,
  onOpenEditAssignment,
  onDeleteMeteringPoint,
  onRemoveAssignment,
  onOpenPlanes,
}: MeteringPointRowProps) {
  const { t } = useTranslation()
  const historyId = `meter-history-${point.id}`
  const canWrite = isManagedScope && !readOnly
  const selected = historyOpen || selection?.selected.has(point.id)

  const sortedAssignments = useMemo(
    () => assignments.filter(item => getAssignmentState(item, todayIso) !== 'ended').sort((left, right) => {
      const stateDelta = assignmentStateSortOrder(getAssignmentState(left, todayIso))
        - assignmentStateSortOrder(getAssignmentState(right, todayIso))
      return stateDelta || right.valid_from.localeCompare(left.valid_from)
    }),
    [assignments, todayIso],
  )
  const current = sortedAssignments.filter((assignment) => getAssignmentState(assignment, todayIso) === 'current')
  const earlierCount = assignments.length - sortedAssignments.length
  const previous = earlierCount === 1 ? assignments.find(item => getAssignmentState(item, todayIso) === 'ended') : undefined
  const hasArchivedAssignment = assignments.some(assignment => assignment.participant_anonymized_at)

  const typeLabel = t(`pages.meteringPoints.meterTypes.${point.meter_type}`)
  const location = point.location_description?.trim() ?? ''
  const needsAttention = meteringPointNeedsAttention(point, health, holderLess)
  const showDataIssue = needsAttention && health !== 'green' && health !== 'unknown'
  // Participants can inspect their own readings, but the quality tab is management-only.
  const qualityLink = isManagedScope && !selection ? `/metering-data?metering_point=${point.id}&tab=quality` : undefined
  const dataIssueLabel = t(health === 'no_data' ? 'pages.meteringPoints.health.noReadings' : `pages.meteringPoints.health.${health}`)

  function assignmentMenuItems(assignment: MeteringPointAssignment, section?: string): ActionMenuItem[] {
    if (!canEditAssignment(assignment)) return []
    return [{
      key: 'edit-assignment',
      label: t('pages.meteringPoints.editAssignTitle'),
      section,
      icon: <FontAwesomeIcon icon={faPen} fixedWidth />,
      onClick: () => onOpenEditAssignment(assignment),
    }, {
      key: 'remove-assignment',
      label: t('pages.meteringPoints.removeAssignTitle'),
      section,
      icon: <FontAwesomeIcon icon={faTrash} fixedWidth />,
      danger: true,
      disabled: deleteAssignmentPending || dialogLoading,
      onClick: () => onRemoveAssignment(assignment),
    }]
  }

  const chartLabel = t('pages.meteringPoints.chartFor', { meterId: point.meter_id })
  const assignmentSection = current.length ? t('pages.meteringPoints.columns.holder') : undefined
  const pointSection = current.length ? t('pages.meteringPoints.columns.meter') : undefined
  const pointMenuItems: ActionMenuItem[] = []
  if (canWrite) {
    if (assignmentsAvailable) pointMenuItems.push({
      key: 'assign',
      section: assignmentSection,
      label: t('pages.meteringPoints.assign'),
      icon: <FontAwesomeIcon icon={faUserPlus} fixedWidth />,
      onClick: () => onOpenCreateAssignModal(point.id),
    })
    if (current.length === 1) pointMenuItems.push(...assignmentMenuItems(current[0], assignmentSection))
    if (onOpenPlanes) pointMenuItems.push({
      key: 'planes',
      section: pointSection,
      label: t('pages.meteringPoints.planes.menu'),
      icon: <FontAwesomeIcon icon={faSolarPanel} fixedWidth />,
      onClick: () => onOpenPlanes(point),
    })
    pointMenuItems.push({
      key: 'edit',
      section: pointSection,
      label: t('common.edit'),
      icon: <FontAwesomeIcon icon={faPen} fixedWidth />,
      onClick: () => onOpenEditMeteringPoint(point),
    })
    if (canDeleteData) {
      pointMenuItems.push({
        key: 'delete-data',
        section: pointSection,
        label: t('pages.meteringPoints.deleteData.button'),
        icon: <FontAwesomeIcon icon={faDatabase} fixedWidth />,
        danger: true,
        onClick: () => onOpenDeleteDataModal(point),
      })
    }
    pointMenuItems.push({
      key: 'delete',
      section: pointSection,
      label: t('common.delete'),
      icon: <FontAwesomeIcon icon={faTrash} fixedWidth />,
      disabled: hasArchivedAssignment || point.history_protected || deleteMeteringPointPending || dialogLoading,
      hint: hasArchivedAssignment ? t('pages.meteringPoints.deleteArchivedAssignment')
        : point.history_protected ? t('pages.meteringPoints.deleteNeedsNoHistory') : undefined,
      danger: true,
      onClick: () =>
        confirm({
          title: t('pages.meteringPoints.deleteTitle'),
          message: t('pages.meteringPoints.deleteMessage', {
            meterId: point.meter_id,
            readingCount: point.reading_count,
            assignmentCount: point.assignment_count,
          }),
          confirmText: t('pages.meteringPoints.deleteConfirm'),
          isDangerous: true,
          onConfirm: () => onDeleteMeteringPoint(point.id),
        }),
    })
  }

  function renderAssignment(assignment: MeteringPointAssignment) {
    const state = getAssignmentState(assignment, todayIso)
    const upcoming = state === 'upcoming'
    const ended = state === 'ended'
    const start = formatShortDate(assignment.valid_from, settings)
    const name = nameOf(assignment)
    const menu = ended ? assignmentMenuItems(assignment) : []
    return (
      <div
        key={assignment.id}
        className={`metering-holder-entry${ended ? ' metering-previous muted' : ''}`}
        id={ended ? historyId : undefined}
        tabIndex={ended ? -1 : undefined}
      >
        <div className="metering-holder-person">
          <div className="metering-holder-identity">
            {ended ? (
              <span><span className="visually-hidden">{t('pages.meteringPoints.assignmentState.ended')} </span>{name}</span>
            ) : <strong className="metering-holder-name">{name}</strong>}
            {upcoming && <Badge status="upcoming" domain="assignment">{t('pages.meteringPoints.assignmentState.upcoming')}</Badge>}
            {assignment.allocation_mode === 'community' && <Badge tone="tag">{t('pages.meteringPoints.communityBadge')}</Badge>}
            {!ended && (upcoming || current.length > 1) && renderAssignmentActions(assignment)}
          </div>
          {menu.length > 0 && (
            <ActionMenu
              label={t('pages.meteringPoints.history.actions', { name, meterId: point.meter_id })}
              icon={<FontAwesomeIcon icon={faEllipsis} fixedWidth />}
              iconOnly
              items={menu}
            />
          )}
        </div>
        <span className="metering-holder-validity">
          {assignment.valid_to
            ? <>{start} – {formatShortDate(assignment.valid_to, settings)}</>
            : t(upcoming ? 'pages.meteringPoints.fromDate' : 'pages.meteringPoints.since', { date: start })}
        </span>
      </div>
    )
  }

  function renderHolder() {
    if (!assignmentsAvailable) return <span className="muted">{t('pages.meteringPoints.assignmentsUnavailable')}</span>
    if (sortedAssignments.length) return sortedAssignments.map(renderAssignment)
    if (canWrite && point.is_active && !selection) {
      return (
        <button
          className="button button-outline button-compact"
          type="button"
          onClick={() => onOpenCreateAssignModal(point.id)}
        >
          <FontAwesomeIcon icon={faUserPlus} fixedWidth />
          {t('pages.meteringPoints.assign')}
        </button>
      )
    }
    return renderDash(t('pages.meteringPoints.noAssignments'))
  }

  function renderDash(label: string) {
    return <span className="muted"><span aria-hidden="true">—</span><span className="visually-hidden">{label}</span></span>
  }

  function reading(value: string | null, label: string) {
    const [date, time] = value ? formatDateTime(value, settings).split(' ') : []
    return (
      <>
        <span className="metering-fact-label" aria-hidden="true">{label}</span>
        {value ? (
          <time dateTime={value}>{date} <span className="muted">{time}</span></time>
        ) : renderDash(t('pages.meteringPoints.neverReceivedData'))}
      </>
    )
  }

  const qualityLabel = t(`pages.meteringPoints.health.${health}`)

  return (
    <tbody role="rowgroup" className="metering-point-card">
      <tr
        role="row"
        className={`metering-point-row${point.is_active ? '' : ' is-inactive'}${selected ? ' is-selected' : ''}${selection ? ' is-selecting' : ''}`}
        onClick={selection ? toggleOnRowClick(() => selection.toggle(point.id)) : undefined}
      >
        <td role="cell" className="metering-point-title">
          {canWrite && selection && (
            <label className="checkbox-target">
              <input
                type="checkbox"
                aria-label={t('pages.meteringPoints.bulk.select', { meterId: point.meter_id })}
                checked={selection.selected.has(point.id)}
                disabled={selection.isPending}
                onChange={() => selection.toggle(point.id)}
              />
            </label>
          )}
          <span className="metering-point-type" role="img" aria-label={typeLabel} title={typeLabel}>
            <FontAwesomeIcon icon={METER_TYPE_ICON[point.meter_type]} fixedWidth />
          </span>
          <div className="metering-point-id">
            <span className="metering-point-id-main"><strong>{point.meter_id}</strong></span>
            {!point.is_active && <Badge tone="neutral">{t('pages.meteringPoints.inactive')}</Badge>}
            {point.has_behind_meter_generation && <span className="muted">{t('behindMeter.badge')}</span>}
            {(location || point.secondary_meter_id) && (
              <span className="muted metering-point-subtitle">
                {location}{location && point.secondary_meter_id && ' · '}
                {point.secondary_meter_id && <span title={t('pages.meteringPoints.secondaryId', { id: point.secondary_meter_id })}>{point.secondary_meter_id}</span>}
              </span>
            )}
          </div>
        </td>
        {isManagedScope && (
          <td role="cell" colSpan={2} className="metering-point-holder">
            {needsAttention && holderLess && (
              <IssueText
                title={t('pages.meteringPoints.holderLessHint')}
                onClick={canWrite && assignmentsAvailable && !selection ? () => onOpenCreateAssignModal(point.id) : undefined}
              >
                {t('pages.meteringPoints.holderLessBadge')}
              </IssueText>
            )}
            {renderHolder()}
            {assignmentsAvailable && previous && renderAssignment(previous)}
            {assignmentsAvailable && earlierCount > 1 && (
              <button
                type="button"
                className="button button-compact button-ghost metering-history-link"
                id={historyId}
                onClick={onHistory}
                disabled={!!selection}
                aria-expanded={historyOpen}
              >
                <FontAwesomeIcon icon={faClockRotateLeft} fixedWidth />
                {t('pages.meteringPoints.history.button', { count: earlierCount })}
                <span className="visually-hidden"> {point.meter_id}</span>
              </button>
            )}
          </td>
        )}
        <td role="cell" className="metering-point-last">
          {reading(point.last_reading_at, t('pages.meteringPoints.columns.lastReading'))}
        </td>
        <td role="cell" className="metering-point-first">
          {reading(point.first_reading_at, t('pages.meteringPoints.columns.firstReading'))}
        </td>
        <td role="cell" className="metering-point-quality">
          <span className="metering-fact-label" aria-hidden="true">{t('pages.meteringPoints.columns.dataQuality')}</span>
          {showDataIssue ? (
            <IssueText
              tone={health === 'red' ? 'error' : 'warning'}
              to={qualityLink}
              aria-label={qualityLink ? t('pages.meteringPoints.health.issueFor', { meterId: point.meter_id, status: dataIssueLabel }) : undefined}
              title={qualityLink ? t('pages.meteringPoints.health.linkHint') : undefined}
            >
              {dataIssueLabel}
            </IssueText>
          ) : qualityLink ? (
            <Link to={qualityLink} title={t('pages.meteringPoints.health.linkHint')}>{qualityLabel}</Link>
          ) : qualityLabel}
          {point.reading_count > 0 && (
            <span className="muted">{t('pages.meteringPoints.readings', { count: point.reading_count })}</span>
          )}
        </td>
        <td role="cell" className="metering-point-actions">
          {!selection && (
            <ActionTooltip label={chartLabel}>
              <Link
                className="button button-secondary button-compact button-icon"
                to={`/metering/chart?metering_point=${point.id}`}
                aria-label={chartLabel}
              >
                <FontAwesomeIcon icon={faChartLine} fixedWidth />
              </Link>
            </ActionTooltip>
          )}
          {canWrite && !selection && (
            <ActionMenu
              label={t('pages.meteringPoints.moreActionsFor', { meterId: point.meter_id })}
              icon={<FontAwesomeIcon icon={faEllipsis} fixedWidth />}
              iconOnly
              items={pointMenuItems}
            />
          )}
        </td>
      </tr>
    </tbody>
  )
}
