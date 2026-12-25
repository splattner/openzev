import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent, type ReactNode, type Ref } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { DetailPane } from '../../components/DetailPane'
import { MeterAssignmentDetails } from '../../components/MeterAssignmentDetails'
import { SearchInput } from '../../components/SearchInput'
import { DIALOG_FOCUS_FALLBACK } from '../../components/useDialogBehavior'
import { getAssignmentState } from '../../lib/meteringPoints'
import { createSearch } from '../../lib/search'
import { useMinWidth } from '../../lib/useMinWidth'
import type { AppSettings, MeteringPoint, MeteringPointAssignment } from '../../types/api'

/** The pane shows a meter only while it is in the visible inventory, including on Back or a deep link. */
export function useAssignmentHistory(
  points: MeteringPoint[],
  assignmentsByPoint: Map<string, MeteringPointAssignment[]>,
  todayIso: string,
  enabled: boolean,
) {
  const location = useLocation()
  const params = new URLSearchParams(location.search)
  const navigate = useNavigate()
  const [splitRef, wide] = useMinWidth<HTMLDivElement>(58)
  const titleRef = useRef<HTMLHeadingElement>(null)
  const listRef = useRef<HTMLDivElement>(null)
  const previous = useRef<string | undefined>(undefined)
  const scroll = useRef<number | null>(null)
  const requested = params.get('history')
  const ended = enabled && requested ? (assignmentsByPoint.get(requested) ?? [])
    .filter(item => getAssignmentState(item, todayIso) === 'ended')
    .sort((a, b) => b.valid_from.localeCompare(a.valid_from)) : []
  const hasHistory = ended.length > 1
  const point = hasHistory ? points.find(item => item.id === requested) : undefined
  const id = point?.id
  const listHidden = !!id && !wide

  function open(pointId: string) {
    if (!wide) scroll.current = window.scrollY
    const next = new URLSearchParams(params)
    next.set('history', pointId)
    navigate({ search: next.toString(), hash: location.hash }, {
      replace: !!id,
      state: id ? location.state : { ...location.state, meterHistoryFrom: params.toString() },
    })
  }

  function close() {
    const next = new URLSearchParams(params)
    next.delete('history')
    // Rewind only our own opening step. Preserve any subsequent sort or filter changes.
    if (location.state?.meterHistoryFrom === next.toString()) navigate(-1)
    else navigate({ search: next.toString(), hash: location.hash }, { replace: true })
  }

  // A saved edit or removal can leave this meter with only inline assignments. Keep the parameter
  // while a filter hides the meter: the attention view is incomplete until data quality has loaded.
  useEffect(() => {
    if (!requested || !enabled || hasHistory) return
    const next = new URLSearchParams(location.search)
    next.delete('history')
    navigate({ search: next.toString(), hash: location.hash }, { replace: true })
  }, [requested, enabled, hasHistory, location.search, location.hash, navigate])

  useLayoutEffect(() => {
    if (listHidden) {
      scroll.current ??= window.scrollY
      listRef.current?.parentElement?.scrollIntoView?.({ block: 'start', behavior: 'instant' })
    } else if (scroll.current !== null) {
      if (window.scrollY !== scroll.current) window.scrollTo(0, scroll.current)
      scroll.current = null
    }
    if (id && id !== previous.current) {
      titleRef.current?.focus({ preventScroll: true })
    } else if (!id && previous.current) {
      // The confirmation dialog falls back to the heading when its opener
      // is disabled during deletion. Return to the surviving inline entry.
      const active = document.activeElement
      if (active === document.body || active?.matches(DIALOG_FOCUS_FALLBACK)) {
        const trigger = document.getElementById(`meter-history-${previous.current}`)
        const target = trigger ?? listRef.current?.querySelector('table')
        target?.focus()
      }
    }
    previous.current = id
  }, [id, listHidden])

  return { point, ended, open, close, splitRef, listRef, titleRef, wide, listHidden }
}

type HistoryProps = {
  point: MeteringPoint
  assignments: MeteringPointAssignment[]
  nameOf: (assignment: MeteringPointAssignment) => string
  renderActions: (assignment: MeteringPointAssignment) => ReactNode
  settings: AppSettings
  titleRef: Ref<HTMLHeadingElement>
  onClose: () => void
}

export function MeteringAssignmentHistory({ point, assignments, nameOf, renderActions, settings, titleRef, onClose }: HistoryProps) {
  const { t } = useTranslation()
  const [query, setQuery] = useState('')
  const { matches: matchesQuery } = createSearch(query)
  const matches = assignments.filter(assignment => {
    // Include the years inside a multi-year assignment.
    const from = Number(assignment.valid_from.slice(0, 4))
    const to = Number((assignment.valid_to ?? assignment.valid_from).slice(0, 4))
    const years = Array.from({ length: to - from + 1 }, (_, index) => String(from + index))
    return matchesQuery(nameOf(assignment), ...years)
  })
  const search = t('pages.meteringPoints.history.search')

  function clearOnEscape(event: KeyboardEvent<HTMLInputElement>) {
    // The first Escape clears the search. The pane closes on the next one.
    if (event.key !== 'Escape' || !query) return
    event.preventDefault()
    setQuery('')
  }

  return (
    <DetailPane
      title={t('pages.meteringPoints.history.title')}
      subtitle={[point.meter_id, point.location_description?.trim()].filter(Boolean).join(' · ')}
      tone="brand"
      titleRef={titleRef}
      onClose={onClose}
    >
      <div className="metering-history-search">
        <SearchInput value={query} placeholder={search} aria-label={search} onChange={event => setQuery(event.target.value)} onKeyDown={clearOnEscape} />
        <span role="status" className="muted">
          {query.trim()
            ? t('pages.meteringPoints.history.matches', { count: matches.length, total: assignments.length })
            : t('pages.meteringPoints.history.entries', { count: assignments.length })}
        </span>
      </div>
      {/* Remount on a new query so the results start at the top. */}
      <ul className="metering-assignment-list" key={query}>
        {matches.map(assignment => (
          <li key={assignment.id} className="metering-assignment-row">
            <MeterAssignmentDetails assignment={assignment} settings={settings}>
              <strong>{nameOf(assignment)}</strong>
            </MeterAssignmentDetails>
            {renderActions(assignment)}
          </li>
        ))}
      </ul>
      {!matches.length && <p className="muted metering-history-empty">{t('pages.meteringPoints.history.empty')}</p>}
    </DetailPane>
  )
}
