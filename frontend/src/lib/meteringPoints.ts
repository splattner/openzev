import type { MeteringPointAssignment } from '../types/api'

export const METERING_POINT_FILTER_KEYS = {
  search: 'search',
  view: 'view',
  type: 'type',
  building: 'building',
} as const

export type AssignmentState = 'current' | 'upcoming' | 'ended'

export function getAssignmentState(assignment: Pick<MeteringPointAssignment, 'valid_from' | 'valid_to'>, todayIso: string): AssignmentState {
  if (assignment.valid_from > todayIso) return 'upcoming'
  if (assignment.valid_to && assignment.valid_to < todayIso) return 'ended'
  return 'current'
}

/** Whether `assignment` is in force today — i.e. its meter currently has a holder. */
export function isAssignmentCurrent(assignment: MeteringPointAssignment, todayIso: string): boolean {
  return getAssignmentState(assignment, todayIso) === 'current'
}

export function assignmentStateSortOrder(state: AssignmentState): number {
  if (state === 'current') return 0
  if (state === 'upcoming') return 1
  return 2
}
