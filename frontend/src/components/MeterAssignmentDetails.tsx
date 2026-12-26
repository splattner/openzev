import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { formatShortDate } from '../lib/appSettings'
import type { AssignmentState } from '../lib/meteringPoints'
import type { AppSettings, MeteringPointAssignment } from '../types/api'
import { Badge } from './Badge'

export function MeterAssignmentDetails({ assignment, state, settings, children }: {
    assignment: Pick<MeteringPointAssignment, 'valid_from' | 'valid_to' | 'allocation_mode'>
    /** Omit where every entry shares one state, as in a list of ended assignments. */
    state?: AssignmentState
    settings: AppSettings
    children: ReactNode
}) {
    const { t } = useTranslation()
    return (
        <div className="metering-assignment-main">
            <span className="metering-assignment-line">
                {children}
                {state && state !== 'current' && (
                    <Badge status={state} domain="assignment">{t(`pages.meteringPoints.assignmentState.${state}`)}</Badge>
                )}
                {assignment.allocation_mode === 'community' && <Badge tone="tag">{t('pages.meteringPoints.communityBadge')}</Badge>}
            </span>
            <span className="muted">
                {formatShortDate(assignment.valid_from, settings)} –{' '}
                {assignment.valid_to ? formatShortDate(assignment.valid_to, settings) : t('pages.meteringPoints.openEnded')}
            </span>
        </div>
    )
}
