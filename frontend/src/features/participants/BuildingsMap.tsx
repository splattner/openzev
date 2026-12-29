import { Component, lazy, Suspense, useMemo, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Notice } from '../../components/Notice'
import { PageSkeleton } from '../../components/PageSkeleton'
import type { Building, BuildingFootprint } from '../../types/api'
import type { BuildingMapTiles } from '../../lib/api/zev'

const BuildingMapLayer = lazy(() => import('./BuildingMapLayer'))

class MapBoundary extends Component<{ children: ReactNode; fallback: ReactNode }> {
    state = { failed: false }

    static getDerivedStateFromError() {
        return { failed: true }
    }

    render() {
        return this.state.failed ? this.props.fallback : this.props.children
    }
}

export interface BuildingMapEntry {
    id: string
    name: string
    address: string
    footprint?: BuildingFootprint | null
    participants: string[]
}

export interface BuildingMapGroup {
    footprint: BuildingFootprint
    buildings: BuildingMapEntry[]
}

/** One-line address of a building. */
export function buildingMapAddress(building: Building): string {
    return [building.address_line1, building.address_line2, [building.postal_code, building.city].filter(Boolean).join(' ')]
        .filter((part) => part.trim())
        .join(', ')
}

export function toMapEntries(buildings: Building[]): BuildingMapEntry[] {
    return buildings.map((building) => ({
        id: building.id,
        name: building.name,
        address: buildingMapAddress(building),
        footprint: building.building_footprint,
        participants: building.current_participants.map((participant) => participant.display_name),
    }))
}

// Buildings that resolve to the exact same cached footprint (two entries for
// one house) would be drawn twice — group them into one polygon with every
// building in its popup instead.
export function groupBuildingsByFootprint(entries: BuildingMapEntry[]): BuildingMapGroup[] {
    const groups = new Map<string, BuildingMapGroup>()
    for (const entry of entries) {
        if (!entry.footprint) continue
        const key = JSON.stringify(entry.footprint)
        const existing = groups.get(key)
        if (existing) {
            existing.buildings.push(entry)
        } else {
            groups.set(key, { footprint: entry.footprint, buildings: [entry] })
        }
    }
    return [...groups.values()]
}

export function countUnlocated(entries: BuildingMapEntry[]): number {
    return entries.filter((entry) => !entry.footprint).length
}

interface BuildingsMapProps {
    buildings: Building[]
    tiles: BuildingMapTiles
}

/** The participants page map (ADR 0012, amended): where the meters are, not where invoices go. */
export function BuildingsMap({ buildings, tiles }: BuildingsMapProps) {
    const { t } = useTranslation()
    const entries = useMemo(() => toMapEntries(buildings), [buildings])
    const groups = useMemo(() => groupBuildingsByFootprint(entries), [entries])
    const missing = useMemo(() => countUnlocated(entries), [entries])

    if (groups.length === 0) {
        return <p className="muted">{t('pages.participants.map.empty')}</p>
    }

    return (
        <MapBoundary fallback={
            <Notice tone="warning" actions={
                <button type="button" className="button button-secondary button-compact" onClick={() => window.location.reload()}>
                    {t('pages.participants.map.reload')}
                </button>
            }>
                {t('pages.participants.map.unavailable')}
            </Notice>
        }>
            <div style={{ overflowWrap: 'anywhere' }}>
                <p className="muted">
                    {t('pages.participants.map.tilePrivacy', { host: tiles.host })}
                </p>
                <div style={{ height: '350px', borderRadius: '0.75rem', overflow: 'hidden' }}>
                    <Suspense fallback={<PageSkeleton variant="map" />}>
                        <BuildingMapLayer groups={groups} tiles={tiles} />
                    </Suspense>
                </div>
                {missing > 0 && (
                    <p className="muted mt-05">
                        {t('pages.participants.map.notShown', { count: missing })}
                    </p>
                )}
            </div>
        </MapBoundary>
    )
}
