import { act, createElement } from 'react'
import { afterEach, expect, it, vi } from 'vitest'
import { BuildingsMap } from '../src/features/participants/BuildingsMap'
import type { Building } from '../src/types/api'
import { renderWithProviders } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

const download = vi.hoisted(() => Promise.withResolvers<void>())
vi.mock('../src/features/participants/BuildingMapLayer', async () => {
  await download.promise
  throw new Error('Map module unavailable')
})
vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))

const cleanups: (() => void)[] = []
afterEach(() => {
  cleanups.splice(0).forEach(cleanup => cleanup())
  vi.restoreAllMocks()
})

it('reserves the map frame and keeps the participant list when the module fails', async () => {
  const building = {
    address_line1: '', address_line2: '', postal_code: '', city: '', current_participants: [],
    building_footprint: { type: 'Polygon', coordinates: [] },
  } as Building
  const tiles = { url: 'https://tiles.example.org/{z}/{x}/{y}.png', host: 'tiles.example.org', attribution: '' }
  const { container } = await renderWithProviders(createElement('main', null,
    createElement(BuildingsMap, { buildings: [building], tiles }),
    createElement('table'),
  ), cleanups)
  const list = container.querySelector('table')!
  expect(container.querySelector<HTMLElement>('.skeleton-block')?.parentElement?.style.height).toBe('350px')
  expect(container.textContent).toContain('pages.participants.map.tilePrivacy')

  vi.spyOn(console, 'error').mockImplementation(() => {})
  await act(async () => download.resolve())
  await waitForCondition(() => !!container.querySelector('[role="status"]'), 'map warning')
  expect(container.textContent).toContain('pages.participants.map.unavailable')
  expect(container.querySelector('[role="status"] button')?.textContent).toBe('pages.participants.map.reload')
  expect(container.querySelector('table')).toBe(list)
})
