import MockAdapter from 'axios-mock-adapter'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MantineProvider } from '@mantine/core'
import { MemoryRouter } from 'react-router-dom'
import { AdminDynamicSourcesPanel } from '../src/pages/AdminDynamicSourcesPanel'
import { queryKeys } from '../src/lib/api/queryKeys'
import { waitForCondition } from './helpers/waitForCondition'
import { api } from '../src/lib/api/client'
import {
  clearDynamicSourcePrices,
  createDynamicTariffSource,
  deleteDynamicTariffSource,
  discoverDynamicTariffSource,
  fetchDynamicPriceHistory,
  fetchDynamicTariffSources,
  queueDynamicSourceFetch,
} from '../src/lib/api/tariffs'
import {
  BFE_RMP_URLS,
  dynamicSourceOptions,
  impliedEnergyType,
  isMarketPriceSource,
  isQuarterlyReferenceSource,
} from '../src/features/tariffs/dynamicSources'
import { de } from '../src/i18n/locales/de'
import { en } from '../src/i18n/locales/en'
import { fr } from '../src/i18n/locales/fr'
import { it as italian } from '../src/i18n/locales/it'
import type { DynamicApiVersion, DynamicTariffSource } from '../src/types/api'

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: vi.fn() }) }))
vi.mock('../src/lib/appSettings', async importOriginal => ({
  ...await importOriginal<typeof import('../src/lib/appSettings')>(),
  useAppSettings: () => ({ settings: {} }),
}))

/**
 * The tariff form's "dynamic price source" picker: which energy type a
 * source implies, and which sources are worth offering once that energy
 * type is already locked (editing an existing version).
 */
function source(overrides: Partial<DynamicTariffSource> = {}): DynamicTariffSource {
  return {
    id: 'src-1',
    label: 'Example dynamic grid',
    url: 'https://prices.example.test/tariffs',
    api_version: 'v1_0_5',
    tariff_type: 'grid',
    tariff_name: 'vario',
    enabled: true,
    empty_on_not_found: false,
    last_fetch_status: 'ok',
    last_fetch_at: '2026-09-11T12:00:00Z',
    last_success_at: '2026-09-11T12:00:00Z',
    last_fetch_error: '',
    covers_from: '2025-12-11T00:00:00Z',
    covers_to: '2026-09-12T00:00:00Z',
    point_count: 100,
    linked_tariff_count: 2,
    linked_zev_count: 1,
    supports_backfill: true,
    aggregated_tariff_types: [],
    created_at: '2026-09-01T10:00:00Z',
    updated_at: '2026-09-11T12:00:00Z',
    ...overrides,
  }
}

describe('impliedEnergyType', () => {
  it('is grid for consumption-oriented VSE types', () => {
    for (const type of ['electricity', 'grid', 'metering', 'national_fees', 'dso', 'dso_complete', 'integrated', 'integrated_complete', 'regional_fees'] as const) {
      expect(impliedEnergyType(source({ tariff_type: type }))).toBe('grid')
    }
  })

  it('offers feed-in remuneration but excludes storage-qualified refunds', () => {
    expect(impliedEnergyType(source({ tariff_type: 'feed_in' }))).toBe('feed_in')
    expect(impliedEnergyType(source({ tariff_type: 'refund' }))).toBeNull()
    expect(dynamicSourceOptions([source({ tariff_type: 'refund' })])).toEqual([])
  })
})

describe('dynamicSourceOptions', () => {
  const grid = source({ id: 'grid-src', tariff_type: 'grid' })
  const feedIn = source({ id: 'feed-in-src', tariff_type: 'feed_in', label: 'BKW feed-in' })

  it('offers every source when nothing is locked yet — a brand-new tariff', () => {
    expect(dynamicSourceOptions([grid, feedIn])).toEqual([grid, feedIn])
  })

  it('filters to sources matching the locked energy type — an existing version', () => {
    expect(dynamicSourceOptions([grid, feedIn], 'grid')).toEqual([grid])
    expect(dynamicSourceOptions([grid, feedIn], 'feed_in')).toEqual([feedIn])
  })

  it('offers nothing for a locked energy type no source can serve', () => {
    // 'local' (onsite solar) has no dynamic counterpart at all — no operator
    // publishes a fetchable price for a ZEV's own production.
    expect(dynamicSourceOptions([grid, feedIn], 'local')).toEqual([])
  })

  it('treats a missing lock the same as none — null or undefined', () => {
    expect(dynamicSourceOptions([grid, feedIn], null)).toEqual([grid, feedIn])
    expect(dynamicSourceOptions([grid, feedIn], undefined)).toEqual([grid, feedIn])
  })
})

describe('statutory premium sources (SPEC-2026-feed-in-spot-premium §7.1)', () => {
  const quarterly = (tariff_name: string) => source({ api_version: 'bfe_rmp', tariff_type: 'feed_in', url: BFE_RMP_URLS.quarterly, tariff_name })

  it('offers a disabled market source only to the tariff that already links it', () => {
    const disabled = source({ api_version: 'bfe_market_price', tariff_type: 'feed_in', enabled: false })
    expect(dynamicSourceOptions([disabled])).toEqual([])
    expect(dynamicSourceOptions([disabled], 'feed_in', disabled.id)).toEqual([disabled])
    expect(isMarketPriceSource(source({ api_version: 'bfe_market_price', tariff_type: 'grid' }))).toBe(false)
  })

  it('prices the premium only from BFE’s market price', () => {
    expect(isMarketPriceSource(source({ api_version: 'bfe_market_price', tariff_type: 'feed_in' }))).toBe(true)
    expect(isMarketPriceSource(source({ tariff_type: 'feed_in' }))).toBe(false)
    expect(isMarketPriceSource(quarterly('pv'))).toBe(false)
  })

  it('takes the quarterly reference price of a technology with a statutory minimum', () => {
    expect(isQuarterlyReferenceSource(quarterly('pv'))).toBe(true)
    expect(isQuarterlyReferenceSource(quarterly('wasserkraft'))).toBe(true)
    // No statutory minimum, so no premium.
    expect(isQuarterlyReferenceSource(quarterly('windenergie'))).toBe(false)
    expect(isQuarterlyReferenceSource(quarterly('biomasse'))).toBe(false)
    // The premium needs the quarter's price, not a month's.
    expect(isQuarterlyReferenceSource({ ...quarterly('pv'), url: BFE_RMP_URLS.monthly })).toBe(false)
    expect(isQuarterlyReferenceSource({ ...quarterly('pv'), tariff_type: 'grid' })).toBe(false)
    expect(isQuarterlyReferenceSource({ ...quarterly('pv'), api_version: 'v2_0_0' })).toBe(false)
  })
})

it('names every source API version in every language, so no summary shows a raw key', () => {
  // A new API version fails to compile here until it is named.
  const versions = Object.keys({
    v1_0_5: true, v2_0_0: true, bfe_rmp: true, bfe_market_price: true,
  } satisfies Record<DynamicApiVersion, true>)
  for (const locale of [de, en, fr, italian]) {
    for (const version of versions) {
      expect(locale.pages.dynamicSources.versions).toHaveProperty(version, expect.any(String))
    }
  }
})

it('sorts source reuse by total links and keeps equal totals tied', async () => {
  const client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } })
  client.setQueryData(queryKeys.tariffs.dynamicSources(), [
    source({ id: 'tariffs', label: 'Tariffs', linked_tariff_count: 3, linked_zev_count: 0 }),
    source({ id: 'zevs', label: 'Communities', linked_tariff_count: 0, linked_zev_count: 3 }),
    source({ id: 'both', label: 'Both', linked_tariff_count: 2, linked_zev_count: 2 }),
  ])
  const container = document.createElement('div')
  document.body.append(container)
  const root = createRoot(container)
  try {
    await act(async () => root.render(createElement(MemoryRouter, {},
      createElement(MantineProvider, {}, createElement(QueryClientProvider, { client }, createElement(AdminDynamicSourcesPanel))))))
    const button = Array.from(container.querySelectorAll<HTMLButtonElement>('th button'))
      .find(button => button.textContent?.startsWith('pages.dynamicSources.columns.reuse'))!
    const labels = () => Array.from(container.querySelectorAll('tbody tr')).map(row => row.querySelector('strong')?.textContent)
    const menus = Array.from(container.querySelectorAll('tbody button[aria-haspopup="menu"]'))
    expect(menus.map(menu => menu.textContent)).toEqual(['', '', ''])
    expect(menus.map(menu => menu.getAttribute('aria-label'))).toEqual(expect.arrayContaining([
      'common.actions: Both', 'common.actions: Tariffs', 'common.actions: Communities',
    ]))
    await act(async () => button.click())
    expect(labels()).toEqual(['Both', 'Tariffs', 'Communities'])
    await act(async () => button.click())
    expect(labels()).toEqual(['Tariffs', 'Communities', 'Both'])
    const createActions = () => Array.from(container.querySelectorAll('button'))
      .filter(button => button.textContent === 'pages.dynamicSources.createAction')
    expect(createActions()).toHaveLength(1)
    await act(async () => {
      client.setQueryData(queryKeys.tariffs.dynamicSources(), [])
      await new Promise(resolve => setTimeout(resolve, 0))
    })
    expect(createActions()).toHaveLength(1)
    expect(createActions()[0].closest('.empty-state')).not.toBeNull()
  } finally {
    act(() => root.unmount())
    container.remove()
    client.clear()
  }
})

it('offers a backfill only for a source that supports range queries', async () => {
  const client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } })
  client.setQueryData(queryKeys.tariffs.dynamicSources(), [
    source({ id: 'ranged', label: 'Ranged', supports_backfill: true }),
    source({ id: 'today', label: 'Today only', supports_backfill: false }),
  ])
  const container = document.createElement('div')
  document.body.append(container)
  const root = createRoot(container)
  const menuItems = async (label: string) => {
    const trigger = container.querySelector<HTMLButtonElement>(`tbody button[aria-label="common.actions: ${label}"]`)!
    await act(async () => trigger.click())
    await waitForCondition(() => document.querySelector('[role="menuitem"]') !== null, 'menu items')
    const items = Array.from(document.querySelectorAll('[role="menuitem"]')).map(item => item.textContent)
    await act(async () => trigger.click())
    await waitForCondition(() => document.querySelector('[role="menuitem"]') === null, 'menu closed')
    return items
  }
  try {
    await act(async () => root.render(createElement(MemoryRouter, {},
      createElement(MantineProvider, {}, createElement(QueryClientProvider, { client }, createElement(AdminDynamicSourcesPanel))))))
    expect(await menuItems('Ranged')).toContain('pages.dynamicSources.fetchBackfill')
    const todayOnly = await menuItems('Today only')
    expect(todayOnly).not.toContain('pages.dynamicSources.fetchBackfill')
    // The way to correct a wrongly-negative detection stays.
    expect(todayOnly).toContain('pages.dynamicSources.recheckAction')
  } finally {
    act(() => root.unmount())
    container.remove()
    client.clear()
  }
})

describe('fetchDynamicTariffSources', () => {
  let apiMock: MockAdapter

  beforeEach(() => {
    apiMock = new MockAdapter(api)
  })

  afterEach(() => {
    apiMock.restore()
  })

  it('reads the global, paginated list to the end', () => {
    apiMock.onGet('/tariffs/dynamic-sources/').reply(200, {
      count: 1, next: null, previous: null, results: [source()],
    })

    return expect(fetchDynamicTariffSources()).resolves.toEqual([source()])
  })

  it('creates a manually configured source', async () => {
    apiMock.onPost('/tariffs/dynamic-sources/').reply((config) => {
      expect(JSON.parse(config.data as string)).toEqual({
        label: 'Example grid',
        url: 'https://prices.example.test',
        api_version: 'v1_0_5',
        tariff_type: 'grid',
        tariff_name: 'standard',
      })
      return [201, source({ label: 'Example grid' })]
    })

    const result = await createDynamicTariffSource({
      label: 'Example grid',
      url: 'https://prices.example.test',
      api_version: 'v1_0_5',
      tariff_type: 'grid',
      tariff_name: 'standard',
    })

    expect(result.label).toBe('Example grid')
  })

  it('discovers an endpoint before source creation', async () => {
    apiMock.onPost('/tariffs/dynamic-sources/discover/').reply((config) => {
      expect(JSON.parse(config.data as string)).toEqual({ url: 'https://prices.example.test' })
      return [200, {
        api_version: 'v2_0_0',
        version_detected: true,
        components_discovered: true,
        components: [{ tariff_type: 'grid', tariff_name: 'standard', aggregated_tariff_types: [] }],
      }]
    })

    await expect(discoverDynamicTariffSource('https://prices.example.test')).resolves.toEqual({
      api_version: 'v2_0_0',
      version_detected: true,
      components_discovered: true,
      components: [{ tariff_type: 'grid', tariff_name: 'standard', aggregated_tariff_types: [] }],
    })
  })

  it('requests a bounded price-history window', async () => {
    apiMock.onGet('/tariffs/dynamic-sources/src-1/prices/').reply((config) => {
      expect(config.params).toEqual({ date_from: '2026-09-01', date_to: '2026-09-07' })
      return [200, { source: 'src-1', points: [], gaps: [], stats: {} }]
    })

    const result = await fetchDynamicPriceHistory('src-1', '2026-09-01', '2026-09-07')

    expect(result.source).toBe('src-1')
  })

  it('queues fetches and sends typed clear confirmation in the request body', async () => {
    apiMock.onPost('/tariffs/dynamic-sources/src-1/fetch/', { backfill: true }).reply(202, {
      task_id: 'task-1', correlation_id: 'corr-1', backfill: true, queued_at: '2026-09-11T12:00:00Z',
    })
    apiMock.onDelete('/tariffs/dynamic-sources/src-1/prices/').reply((config) => {
      // The typed-back label is the whole payload: no reason is asked for.
      expect(JSON.parse(config.data as string)).toEqual({ confirmation: 'Example' })
      return [200, { deleted_points: 10 }]
    })

    await expect(queueDynamicSourceFetch('src-1', true)).resolves.toMatchObject({ task_id: 'task-1' })
    await expect(clearDynamicSourcePrices('src-1', 'Example')).resolves.toEqual({ deleted_points: 10 })
  })

  it('deletes a source by id with the typed-back label', async () => {
    // A different endpoint from clearing: /{id}/ removes the source itself,
    // /{id}/prices/ only empties it.
    apiMock.onDelete('/tariffs/dynamic-sources/src-1/').reply((config) => {
      expect(JSON.parse(config.data as string)).toEqual({ confirmation: 'Example' })
      return [204]
    })

    await expect(deleteDynamicTariffSource('src-1', 'Example')).resolves.toBeUndefined()
  })
})
