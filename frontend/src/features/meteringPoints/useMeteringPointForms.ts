import { todayBusinessIso } from '../../lib/dates'
import type {
  Building,
  MeteringPoint,
  MeteringPointAssignment,
  MeteringPointAssignmentInput,
  MeteringPointDataQuality,
  MeteringPointInput,
} from '../../types/api'

export const defaultMeteringPointForm = (): MeteringPointInput => ({
  zev: '',
  meter_id: '',
  secondary_meter_id: '',
  meter_type: 'consumption',
  is_active: true,
  location_description: '',
  has_behind_meter_generation: false,
})

/**
 * Client mirror of the backend's `normalize_secondary_meter_id`: surrounding
 * whitespace is dropped and a blank secondary ID becomes null (cleared),
 * never an empty string. The backend normalizes again, so this only keeps
 * the payload explicit.
 */
export function normalizeSecondaryMeterId(value: string | null | undefined): string | null {
  if (value == null) return null
  const trimmed = value.trim()
  return trimmed === '' ? null : trimmed
}

/** Submit payload for the metering-point form: blank secondary ID clears it. */
export function toMeteringPointPayload(form: MeteringPointInput): MeteringPointInput {
  return { ...form, secondary_meter_id: normalizeSecondaryMeterId(form.secondary_meter_id) }
}

const METERING_POINT_FIELD_ERROR_KEYS = ['meter_id', 'secondary_meter_id', 'meter_type'] as const

/**
 * Field-keyed server validation errors (400) for the metering-point form.
 * The backend reports identity collisions per field
 * (`{"secondary_meter_id": [...]}`); anything else keeps the generic toast
 * path in the caller. Returns at most one message per known field.
 */
export function meteringPointFieldErrors(error: unknown): Record<string, string> {
  const data = (error as { response?: { data?: unknown } })?.response?.data
  if (typeof data !== 'object' || data === null || Array.isArray(data)) return {}
  const record = data as Record<string, unknown>
  const fields: Record<string, string> = {}
  for (const key of METERING_POINT_FIELD_ERROR_KEYS) {
    const value = record[key]
    if (typeof value === 'string' && value.trim()) fields[key] = value
    else if (Array.isArray(value)) {
      const first = value.find((entry): entry is string => typeof entry === 'string' && entry.trim() !== '')
      if (first) fields[key] = first
    }
  }
  return fields
}

export const defaultAssignmentForm = (meteringPointId = ''): MeteringPointAssignmentInput => ({
  metering_point: meteringPointId,
  participant: '',
  valid_from: todayBusinessIso(),
  valid_to: null,
  allocation_mode: 'personal',
})

export type MeteringPointTypeFilter = 'all' | MeteringPoint['meter_type']
/** `'all'`, or the id of one building (#890). */
export type MeteringPointBuildingFilter = string
export type BuildingGroup = { building: Building; points: MeteringPoint[] }

/**
 * Groups already-filtered metering points by building, ordered by building
 * name. A group with no matching card is hidden, except a building that has no
 * metering points at all, which stays visible while no filter is active.
 */
export function groupMeteringPointsByBuilding(
  buildings: Building[],
  points: MeteringPoint[],
  { filtersActive }: { filtersActive: boolean },
): BuildingGroup[] {
  return [...buildings]
    .sort((left, right) => left.name.localeCompare(right.name) || left.id.localeCompare(right.id))
    .map((building) => ({ building, points: points.filter((point) => point.building === building.id) }))
    .filter((group) => group.points.length > 0 || (!filtersActive && group.building.metering_point_count === 0))
}

export type AssignmentState = 'current' | 'upcoming' | 'ended'

export function getAssignmentState(assignment: MeteringPointAssignment, todayIso: string): AssignmentState {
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

function addDaysIso(iso: string, days: number): string {
  const [year, month, day] = iso.split('-').map(Number)
  const date = new Date(year, month - 1, day + days)
  const yyyy = date.getFullYear()
  const mm = String(date.getMonth() + 1).padStart(2, '0')
  const dd = String(date.getDate()).padStart(2, '0')
  return `${yyyy}-${mm}-${dd}`
}

export type NextAssignmentGuidance = {
  /** Suggested `valid_from` for a new assignment: the day after the latest existing `valid_to`, or today if there is no assignment history. */
  suggestedValidFrom: string
  /** Whether an existing assignment on this meter is open-ended (no `valid_to`) and would overlap a new one. */
  hasOpenEndedAssignment: boolean
}

/**
 * Guidance for creating the *next* assignment on a meter that may already
 * have assignment history (e.g. a tenant handover). Mirrors the backend's
 * non-overlap rule (`MeteringPointAssignment._validate_no_overlap`): an
 * open-ended assignment blocks any later one, so it must be closed first.
 */
export function getNextAssignmentGuidance(assignments: MeteringPointAssignment[], todayIso: string): NextAssignmentGuidance {
  const hasOpenEndedAssignment = assignments.some((assignment) => !assignment.valid_to)
  const latestValidTo = assignments
    .map((assignment) => assignment.valid_to)
    .filter((value): value is string => !!value)
    .sort()
    .at(-1)

  return {
    suggestedValidFrom: latestValidTo ? addDaysIso(latestValidTo, 1) : todayIso,
    hasOpenEndedAssignment,
  }
}

// ── Data health (#623) ──────────────────────────────────────────────────────

const HEALTH_WINDOW_DAYS = 30

/** End the window yesterday. Today's readings arrive with the next import. */
export function getMeteringPointHealthWindow(todayIso: string, days = HEALTH_WINDOW_DAYS): { from: string; to: string } {
  return { from: addDaysIso(todayIso, -days), to: addDaysIso(todayIso, -1) }
}

export type MeteringPointHealth = 'green' | 'yellow' | 'red' | 'no_data' | 'unknown'

/**
 * Distinguish a meter that never reported (no_data) from one that stopped reporting (red at 0%
 * completeness). Use unknown while the quality result is unavailable.
 */
export function getMeteringPointHealth(
  point: Pick<MeteringPoint, 'reading_count'>,
  quality: MeteringPointDataQuality | undefined,
): MeteringPointHealth {
  if (point.reading_count === 0) return 'no_data'
  return quality?.severity ?? 'unknown'
}

/**
 * Flag active meters that have readings but no assignment today. Meters without readings already
 * have a separate health warning.
 */
export function isMeteringPointHolderLess(
  point: Pick<MeteringPoint, 'is_active' | 'reading_count'>,
  assignments: MeteringPointAssignment[],
  todayIso: string,
): boolean {
  if (!point.is_active || !point.reading_count) return false
  return !assignments.some((assignment) => isAssignmentCurrent(assignment, todayIso))
}

/** Active points with incomplete data or readings without a current holder need review. */
export function meteringPointNeedsAttention(
  point: Pick<MeteringPoint, 'is_active'>,
  health: MeteringPointHealth,
  holderLess: boolean,
): boolean {
  return point.is_active && (health === 'yellow' || health === 'red' || health === 'no_data' || holderLess)
}

// ── Sort ────────────────────────────────────────────────────────────────────

export type MeteringPointSortColumn = 'meter_id' | 'location' | 'last_reading' | 'holder'
export type MeteringPointSort = MeteringPointSortColumn | `-${MeteringPointSortColumn}`

export function readMeteringPointSort(value: string | null): MeteringPointSort | undefined {
  return ['meter_id', 'location', 'last_reading', 'holder', '-meter_id', '-location', '-last_reading', '-holder'].includes(value ?? '')
    ? value as MeteringPointSort : undefined
}

/** Last reading starts with never/stalest; reverse order puts newest first. */
export function sortMeteringPoints(points: MeteringPoint[], sort: MeteringPointSort = 'meter_id', holderNames = new Map<string, string>(), locale?: string): MeteringPoint[] {
  const collator = new Intl.Collator(locale, { numeric: true })
  const column = sort.replace(/^-/, '')
  const direction = sort.startsWith('-') ? -1 : 1
  return [...points].sort((left, right) => {
    const a = column === 'location' ? left.location_description?.trim() : column === 'holder' ? holderNames.get(left.id) : column === 'last_reading' ? left.last_reading_at : left.meter_id
    const b = column === 'location' ? right.location_description?.trim() : column === 'holder' ? holderNames.get(right.id) : column === 'last_reading' ? right.last_reading_at : right.meter_id
    // Missing names/locations remain last in either direction.
    if (column !== 'last_reading' && !a !== !b) return a ? -1 : 1
    return direction * (collator.compare(a ?? '', b ?? '') || collator.compare(left.meter_id, right.meter_id))
  })
}

// Invalid or stale URL parameters fall back to the unfiltered view. Keep these readers in sync
// with METERING_POINT_FILTER_KEYS.

export const METERING_POINT_FILTER_KEYS = {
  search: 'search',
  view: 'view',
  type: 'type',
  building: 'building',
} as const

/** Not one of the filters: "Clear filters" leaves the sort as it is. */
export const METERING_POINT_SORT_KEY = 'sort'

export function readMeteringPointBuildingFilter(value: string | null): MeteringPointBuildingFilter {
  return value || 'all'
}

export function readMeteringPointTypeFilter(value: string | null): MeteringPointTypeFilter {
  return value === 'consumption' || value === 'production' || value === 'bidirectional' ? value : 'all'
}

/**
 * The list's one counted view (`FilterTabs`): a status, or the meters without a
 * holder today (as `getMeteringPointCounts`' `assignedCount` counts them), or
 * active points needing attention.
 */
export type MeteringPointView = 'all' | 'active' | 'inactive' | 'unassigned' | 'attention'

export function readMeteringPointView(value: string | null): MeteringPointView {
  return value === 'active' || value === 'inactive' || value === 'unassigned' || value === 'attention' ? value : 'all'
}
