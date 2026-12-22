import { createElement } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from '../src/lib/api/client'
import { fetchBuildingMapTiles } from '../src/lib/api/zev'
import { renderWithProviders } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'
import {
  BuildingsMap,
  buildingMapAddress,
  countUnlocated,
  groupBuildingsByFootprint,
  toMapEntries,
  type BuildingMapEntry,
} from '../src/features/participants/BuildingsMap'
import type { Building } from '../src/types/api'

vi.mock('react-i18next', () => ({ useTranslation: () => ({
  t: (key: string, args?: { host?: string }) => args?.host ?? key,
}) }))
vi.mock('react-leaflet', () => ({
  MapContainer: ({ children }: { children: React.ReactNode }) => children,
  TileLayer: ({ url, attribution, referrerPolicy }: { url: string; attribution: string; referrerPolicy: string }) =>
    createElement('div', { 'data-url': url, 'data-credit': attribution, 'data-referrer': referrerPolicy }),
  GeoJSON: () => null,
  useMap: () => ({ fitBounds: vi.fn() }),
}))

const cleanups: (() => void)[] = []
afterEach(() => {
  cleanups.splice(0).forEach(cleanup => cleanup())
  vi.restoreAllMocks()
})

const footprintA = {
  type: 'Polygon' as const,
  coordinates: [[[8.54, 47.36], [8.541, 47.36], [8.5405, 47.3605], [8.54, 47.36]]],
}
const footprintB = {
  type: 'Polygon' as const,
  coordinates: [[[7.4, 46.9], [7.401, 46.9], [7.4005, 46.9005], [7.4, 46.9]]],
}

const entry = (id: string, footprint: BuildingMapEntry['footprint'] = null, participants: string[] = []): BuildingMapEntry => ({
  id, name: `Haus ${id}`, address: 'Weg 1, 3000 Bern', footprint, participants,
})

describe('groupBuildingsByFootprint', () => {
  it('groups buildings that share the exact same footprint into one entry', () => {
    const groups = groupBuildingsByFootprint([entry('1', footprintA), entry('2', footprintA)])
    expect(groups).toHaveLength(1)
    expect(groups[0].buildings.map((b) => b.id)).toEqual(['1', '2'])
  })

  it('keeps buildings with different footprints in separate groups', () => {
    expect(groupBuildingsByFootprint([entry('1', footprintA), entry('2', footprintB)])).toHaveLength(2)
  })

  it('omits buildings without a footprint', () => {
    const groups = groupBuildingsByFootprint([entry('1', footprintA), entry('2', null), entry('3')])
    expect(groups.map((g) => g.buildings.map((b) => b.id))).toEqual([['1']])
  })

  it('returns no groups when nothing is located', () => {
    expect(groupBuildingsByFootprint([entry('1', null)])).toEqual([])
  })
})

describe('countUnlocated', () => {
  it('counts buildings with no footprint (null or undefined)', () => {
    expect(countUnlocated([entry('1', footprintA), entry('2', null), entry('3')])).toBe(2)
  })

  it('is zero when every building is located', () => {
    expect(countUnlocated([entry('1', footprintA)])).toBe(0)
  })
})

describe('toMapEntries', () => {
  const building: Building = {
    id: 'b1', zev: 'z', name: 'Haus A', address_line1: 'Weg 1', address_line2: '', postal_code: '3000', city: 'Bern',
    egid: null, notes: '', metering_point_count: 2, building_footprint: footprintA,
    current_participants: [{ id: 'p1', display_name: 'Anna' }, { id: 'p2', display_name: 'Ben' }],
    created_at: '', updated_at: '',
  }

  it('carries the name, one-line address, footprint and current participants', () => {
    expect(toMapEntries([building])).toEqual([
      { id: 'b1', name: 'Haus A', address: 'Weg 1, 3000 Bern', footprint: footprintA, participants: ['Anna', 'Ben'] },
    ])
  })

  it('leaves a building without an address with an empty address', () => {
    expect(buildingMapAddress({ ...building, address_line1: '', postal_code: '', city: '' })).toBe('')
  })

  it('uses only the configured URL, keeps outline credit and renders provider credit as text', async () => {
    const tiles = { url: 'https://{s}.tiles.example.org:8443/{z}/{x}/{y}{r}.png?key=browser-key', attribution: 'A & B <img src="bad">' }
    vi.spyOn(api, 'get').mockResolvedValue({ data: { enabled: true, tiles } })
    const config = await fetchBuildingMapTiles()
    expect(config).toEqual({ ...tiles, host: 'tiles.example.org:8443' })
    const { container } = await renderWithProviders(createElement(BuildingsMap, { buildings: [building], tiles: config! }), cleanups)
    await waitForCondition(() => !!container.querySelector('[data-url]'), 'map loaded')
    const layer = container.querySelector<HTMLElement>('[data-url]')!
    expect(layer.dataset.url).toBe(tiles.url)
    expect(layer.dataset.referrer).toBe('origin')
    expect(layer.dataset.credit).toContain('openstreetmap.org/copyright')
    expect(layer.dataset.credit).toContain('A &amp; B &lt;img src="bad"&gt;')
    expect(container.textContent).toContain('tiles.example.org:8443')
    expect(container.textContent).not.toContain('browser-key')
  })

  it('never renders a tile layer without a footprint', async () => {
    const tiles = { url: 'https://tiles.example.org/{z}/{x}/{y}.png', host: 'tiles.example.org', attribution: 'Example' }
    const { container } = await renderWithProviders(createElement(BuildingsMap, { buildings: [], tiles }), cleanups)
    expect(container.querySelector('[data-url]')).toBeNull()
    expect(container.textContent).toContain('pages.participants.map.empty')
    expect(container.querySelector('.skeleton-block')).toBeNull()
  })

  it.each([
    { enabled: false, tiles: { url: 'https://tiles.example.org/{z}/{x}/{y}.png' } },
    { enabled: true }, { enabled: true, tiles: { url: 'javascript:alert(1)', attribution: 'Bad' } },
    { enabled: true, tiles: { url: 'https://[broken', attribution: 'Bad' } },
  ])('never chooses a provider for a disabled or unavailable configuration', async data => {
    vi.spyOn(api, 'get').mockResolvedValue({ data })
    expect(await fetchBuildingMapTiles()).toBeNull()
  })
})
