import { afterEach, describe, expect, it, vi } from 'vitest'
import { act, createElement } from 'react'
import { queryKeys } from '../src/lib/api/queryKeys'
import { FeasibilityCalculatorPage } from '../src/pages/FeasibilityCalculatorPage'
import { renderWithProviders, setInputValue } from './helpers/render'

const { calculateFeasibility, fetchFeasibilityPrefill, pushToast, access } = vi.hoisted(() => ({
  calculateFeasibility: vi.fn(),
  fetchFeasibilityPrefill: vi.fn(),
  pushToast: vi.fn(),
  access: { isAdmin: false },
}))

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast }) }))
vi.mock('../src/lib/communityAccess', () => ({ useCommunityAccess: () => access }))
vi.mock('../src/lib/api/zev', () => ({ fetchZevs: vi.fn() }))
vi.mock('../src/lib/api/feasibility', () => ({
  calculateFeasibility,
  fetchFeasibilityPrefill,
  fetchFeasibilityCalculatorEnabled: vi.fn(),
}))

vi.mock('../src/features/feasibility/FeasibilityCashflowChart', () => ({
  FeasibilityCashflowChart: () => null,
}))

vi.mock('../src/features/feasibility/FeasibilityPriceSensitivityChart', () => ({
  FeasibilityPriceSensitivityChart: () => null,
}))

vi.mock('../src/features/feasibility/FeasibilitySensitivityChart', () => ({
  FeasibilitySensitivityChart: () => null,
}))

const DEBOUNCE_MS = 400

const cannedResult = {
  self_consumed_kwh: '8000',
  grid_import_kwh: '2000',
  grid_export_kwh: '1000',
  autarky_rate: '0.8',
  baseline_consumer_cost_chf: '1000',
  baseline_producer_revenue_chf: '500',
  vzev_consumer_cost_chf: '800',
  vzev_producer_revenue_chf: '600',
  consumer_savings_chf: '200',
  producer_gain_chf: '100',
  annual_gross_benefit_chf: '300',
  annual_net_benefit_chf: '250',
  payback_years: '5.5',
  roi: '0.18',
  npv_chf: '1200',
  cashflow_by_year: [],
  sensitivity: [],
  break_even_self_consumption_rate: '0.6',
  price_sensitivity: [],
  equal_split_price_chf_per_kwh: null,
  fair_price_range: null,
  participants: [],
}

const communityA = { id: 'a', name: 'Community A' }
const communityB = { id: 'b', name: 'Community B' }
const prefill = {
  participants: [{ name: 'Flat', annual_production_kwh: '300', annual_consumption_kwh: '500', has_metering_data: true }],
  self_consumption_rate: null,
  retail_price_chf_per_kwh: '900.00000',
  feed_in_price_chf_per_kwh: null,
  internal_energy_price_chf_per_kwh: null,
}

const cleanups: Array<() => void> = []
let container: HTMLDivElement

afterEach(() => {
  cleanups.splice(0).forEach(cleanup => cleanup())
  vi.resetAllMocks()
  vi.useRealTimers()
})

function enter(name: string, value: string) {
  const input = container.querySelector<HTMLInputElement>(`input[name="${name}"]`)!
  act(() => setInputValue(input, value))
  return input
}

async function advance(ms: number) {
  await act(async () => { await vi.advanceTimersByTimeAsync(ms) })
}

async function renderPage(enabled: boolean, zevs = [communityA]) {
  const page = await renderWithProviders(createElement(FeasibilityCalculatorPage), cleanups, client => {
    client.setDefaultOptions({ queries: { staleTime: Infinity, retry: false } })
    client.setQueryData(queryKeys.feasibility.enabled(), enabled)
    client.setQueryData(queryKeys.zev.list(), zevs)
  })
  container = page.container
  return page.client
}

async function startCalculator(zevs = [communityA]) {
  vi.useFakeTimers()
  const client = await renderPage(true, zevs)
  await advance(10) // Initial zero-delay calculation and query observer notification.
  expect(calculateFeasibility).toHaveBeenCalledTimes(1)
  return client
}

async function loadPrefill() {
  await act(async () => container.querySelector<HTMLButtonElement>('section .actions-row button')!.click())
}

function expectCalculating() {
  expect(container.querySelector('.feasibility-results')).toBeNull()
  expect(container.querySelector('[role="alert"]')).toBeNull()
  expect(container.textContent).toContain('pages.feasibility.results.calculating')
}

describe('FeasibilityCalculatorPage debounce effect', () => {
  it('explains a finite payback beside a positive benefit rounded to zero', async () => {
    calculateFeasibility.mockResolvedValue({ ...cannedResult, annual_net_benefit_chf: '0.00', payback_years: '999999999900000000000.0000' })
    await startCalculator()
    expect(container.textContent).toContain('pages.feasibility.results.subCentBenefit')
    expect(container.querySelector('.feasibility-results--long')).not.toBeNull()
  })

  it('does not resubmit when the mutation object identity changes after each render', async () => {
    calculateFeasibility.mockResolvedValue(cannedResult)
    await startCalculator()
    for (let i = 0; i < 10; i++) await advance(DEBOUNCE_MS)
    expect(calculateFeasibility).toHaveBeenCalledTimes(1)
    expect(container.querySelector('.feasibility-results')).not.toBeNull()
  })

  it('hides the previous estimate immediately for valid edits and after correcting an invalid value', async () => {
    calculateFeasibility.mockResolvedValue(cannedResult)
    await startCalculator()
    const production = container.querySelector('input[name="annual_production_kwh"]')!
    expect(production.getAttribute('aria-labelledby')).toBe('production-label production-unit')
    expect(container.textContent).not.toContain('pages.feasibility.form.specificYieldHint')
    expect(container.querySelector('.feasibility-results')).not.toBeNull()

    enter('annual_production_kwh', '11000')
    expectCalculating()
    await advance(DEBOUNCE_MS - 1)
    const empty = enter('annual_production_kwh', '')
    await advance(DEBOUNCE_MS)
    expect(empty.hasAttribute('aria-invalid')).toBe(false)
    act(() => { empty.dispatchEvent(new FocusEvent('focusout', { bubbles: true })) })
    expect(empty.getAttribute('aria-invalid')).toBe('true')
    expect(document.getElementById(empty.getAttribute('aria-describedby')!)?.textContent).toBe('pages.feasibility.form.nonNegative')
    expect(container.querySelector('.feasibility-results')).toBeNull()
    expect(calculateFeasibility).toHaveBeenCalledTimes(1)

    enter('annual_production_kwh', '12000')
    expectCalculating()
    await advance(DEBOUNCE_MS - 1)
    expect(calculateFeasibility).toHaveBeenCalledTimes(1)
    await advance(10)
    expect(calculateFeasibility).toHaveBeenCalledTimes(2)
    expect(container.querySelector('.feasibility-results')).not.toBeNull()
  })

  it('removes the old error and its retry button as soon as a new scenario is entered', async () => {
    calculateFeasibility.mockRejectedValueOnce(new Error('Failed')).mockResolvedValue(cannedResult)
    await startCalculator()
    expect(container.querySelector('[role="alert"] button')).not.toBeNull()
    enter('retail_price_chf_per_kwh', '0.28')
    expectCalculating()
    await advance(DEBOUNCE_MS + 10)
    expect(container.querySelector('.feasibility-results')).not.toBeNull()
  })

  it('ignores a late response while an edit is waiting and replaces that edit on prefill', async () => {
    let finish!: (value: typeof cannedResult) => void
    calculateFeasibility.mockReturnValueOnce(new Promise(resolve => { finish = resolve })).mockResolvedValue(cannedResult)
    await startCalculator()
    enter('annual_production_kwh', '9000')
    finish(cannedResult)
    await advance(100)
    expectCalculating()

    fetchFeasibilityPrefill.mockResolvedValue(prefill)
    await loadPrefill()
    expect(container.textContent).toContain('pages.feasibility.prefill.selfConsumptionRetained')
    expectCalculating()
    await advance(DEBOUNCE_MS - 1)
    expect(calculateFeasibility).toHaveBeenCalledTimes(1)
    await advance(10)
    expect(calculateFeasibility).toHaveBeenCalledTimes(2)
    expect(calculateFeasibility.mock.lastCall?.[0].annual_production_kwh).toBe('300.0000')
    enter('self_consumption_rate_pct', '37')
    expect(container.textContent).not.toContain('pages.feasibility.prefill.selfConsumptionRetained')
  })

  it('hides the computed price for an empty retail price and restores it for zero', async () => {
    calculateFeasibility.mockResolvedValue(cannedResult)
    await startCalculator()
    const mode = container.querySelector<HTMLSelectElement>('select[name="internal_energy_price_mode"]')!
    act(() => {
      mode.value = 'percentage_of_retail'
      mode.dispatchEvent(new Event('change', { bubbles: true }))
    })
    enter('internal_energy_price_pct_of_retail', '50')
    const hint = 'pages.feasibility.form.internalEnergyPriceComputed'
    expect(container.textContent).toContain(hint)
    enter('retail_price_chf_per_kwh', '')
    expect(container.textContent).not.toContain(hint)
    enter('retail_price_chf_per_kwh', '0')
    expect(container.textContent).toContain(hint)
  })

  it('shows only the price warning when prefill makes a retained percentage exceed the limit', async () => {
    calculateFeasibility.mockResolvedValue(cannedResult)
    await startCalculator()
    const mode = container.querySelector<HTMLSelectElement>('select[name="internal_energy_price_mode"]')!
    act(() => {
      mode.value = 'percentage_of_retail'
      mode.dispatchEvent(new Event('change', { bubbles: true }))
    })
    enter('internal_energy_price_pct_of_retail', '125')
    fetchFeasibilityPrefill.mockResolvedValue(prefill)
    await loadPrefill()
    await advance(DEBOUNCE_MS + 10)
    expect(mode.value).toBe('percentage_of_retail')
    expect(container.querySelectorAll('[role="alert"]')).toHaveLength(1)
    expect(container.textContent).toContain('pages.feasibility.form.priceTooHigh')
    expect(container.textContent).not.toContain('pages.feasibility.results.calculating')
    expect(container.querySelector('.feasibility-results')).toBeNull()
    expect(calculateFeasibility).toHaveBeenCalledTimes(1)

    enter('internal_energy_price_pct_of_retail', '50')
    expectCalculating()
    await advance(DEBOUNCE_MS + 10)
    expect(calculateFeasibility.mock.lastCall?.[0]).toMatchObject({
      internal_energy_price_chf_per_kwh: '450.00000',
    })
    expect(container.querySelector('.feasibility-results')).not.toBeNull()
  })

  it('keeps aggregate inputs editable and validates only named participant rows', async () => {
    calculateFeasibility.mockResolvedValue(cannedResult)
    await startCalculator()
    enter('annual_consumption_kwh', '')
    const mode = container.querySelector<HTMLSelectElement>('select[name="energy_input_mode"]')!
    act(() => {
      mode.value = 'participants'
      mode.dispatchEvent(new Event('change', { bubbles: true }))
    })
    expect(container.querySelector('input[name="annual_consumption_kwh"]:invalid')).not.toBeNull()
    expect(container.querySelector('.feasibility-total')).toBeNull()
    enter('annual_consumption_kwh', '7500')
    act(() => container.querySelector<HTMLButtonElement>('.feasibility-participants button')!.click())
    enter('participants.0.annual_consumption_kwh', '-5')
    enter('participants.0.annual_production_kwh', '')
    expect(container.querySelector('input:invalid')).toBeNull()
    await advance(DEBOUNCE_MS + 10)
    expect(calculateFeasibility.mock.lastCall?.[0]).toMatchObject({
      participants: [], annual_consumption_kwh: '7500',
    })

    enter('participants.0.name', 'Flat')
    expect(container.querySelector('input[name="annual_consumption_kwh"]')).toBeNull()
    expect(container.querySelectorAll('input:invalid')).toHaveLength(2)
    expect(container.querySelector('.feasibility-total')).toBeNull()
    act(() => container.querySelector<HTMLButtonElement>('.feasibility-participants > button')!.click())
    enter('participants.1.annual_consumption_kwh', '-1')
    act(() => container.querySelector<HTMLButtonElement>('.feasibility-participant button')!.click())
    expect(container.querySelector<HTMLInputElement>('input[name="participants.0.annual_consumption_kwh"]')?.value).toBe('-1')
    expect(container.querySelector('.feasibility-participant input:required')).toBeNull()
    enter('participants.0.name', 'Flat')
    expect(container.querySelector('.feasibility-participant input:invalid')).not.toBeNull()
    enter('participants.0.name', '  ')
    expect(container.querySelector('input:invalid')).toBeNull()
    expect(container.querySelector<HTMLInputElement>('input[name="annual_consumption_kwh"]')?.value).toBe('7500')
  })

  it('only offers retry for a transient failure and resubmits the same inputs', async () => {
    calculateFeasibility.mockRejectedValueOnce({ isAxiosError: true, response: { status: 503 } })
      .mockResolvedValueOnce(cannedResult)
      .mockRejectedValueOnce({ isAxiosError: true, response: { status: 400, data: { capex_chf: ['Invalid'] } } })
    await startCalculator()
    act(() => container.querySelector<HTMLButtonElement>('[role="alert"] button')!.click())
    await advance(10)
    expect(calculateFeasibility.mock.calls[1][0]).toEqual(calculateFeasibility.mock.calls[0][0])
    expect(container.querySelector('.feasibility-results')).not.toBeNull()
    enter('capex_chf', '4000')
    await advance(DEBOUNCE_MS + 10)
    expect(container.querySelector('[role="alert"]')).not.toBeNull()
    expect(container.querySelector('[role="alert"] button')).toBeNull()
  })

  it.each(['success', 'failure'])('ignores a late prefill %s after the only remaining ZEV changes', async outcome => {
    let finish!: () => void
    fetchFeasibilityPrefill.mockReturnValue(new Promise((resolve, reject) => {
      finish = () => outcome === 'success' ? resolve(prefill) : reject(new Error('A failed'))
    }))
    calculateFeasibility.mockResolvedValue(cannedResult)
    const client = await startCalculator([communityA, communityB])
    const choice = container.querySelector<HTMLSelectElement>('section select')!
    act(() => {
      choice.value = communityA.id
      choice.dispatchEvent(new Event('change', { bubbles: true }))
    })
    await loadPrefill()
    expect(fetchFeasibilityPrefill.mock.calls[0][0]).toBe(communityA.id)
    client.setQueryData(queryKeys.zev.list(), [communityB])
    await advance(10)
    expect(container.querySelector('.feasibility-zev-name')?.textContent).toBe(communityB.name)
    finish()
    await advance(DEBOUNCE_MS + 10)
    expect(pushToast).not.toHaveBeenCalled()
    expect(container.querySelector('[role="alert"]')).toBeNull()
    expect(container.querySelector('.feasibility-participant')).toBeNull()
    expect(calculateFeasibility).toHaveBeenCalledTimes(1)
  })

  it('keeps numbers visible for long duplicate names after sorting and ignores edits to unnamed rows', async () => {
    const name = 'Winterthur'.repeat(6)
    const participants = [1500, 500].map(kwh => ({
      name, annual_consumption_kwh: String(kwh), annual_production_kwh: '0',
      from_grid_kwh: String(kwh), from_local_pool_kwh: '0',
      producer_gain_chf: '0', consumer_savings_chf: '0', net_benefit_chf: '0',
    }))
    calculateFeasibility.mockResolvedValue({ ...cannedResult, participants, grid_export_kwh: '0' })
    await startCalculator([])
    expect(container.querySelector('section .actions-row')).toBeNull()
    const mode = container.querySelector<HTMLSelectElement>('select[name="energy_input_mode"]')!
    act(() => {
      mode.value = 'participants'
      mode.dispatchEvent(new Event('change', { bubbles: true }))
    })
    const sort = container.querySelector<HTMLButtonElement>('th:nth-child(3) button')!
    act(() => sort.click())
    const first = () => container.querySelector('tbody td')?.textContent
    if (first() === name + ' (1)') act(() => sort.click())
    expect(first()).toBe(name + ' (2)')
    const labels = Array.from(container.querySelectorAll('.sankey-participant-label'), label => label.textContent)
    expect(labels).toEqual(expect.arrayContaining([expect.stringContaining('… (1)'), expect.stringContaining('… (2)')]))
    act(() => container.querySelector<HTMLButtonElement>('.feasibility-participants > button')!.click())
    enter('participants.0.annual_production_kwh', '40')
    await advance(DEBOUNCE_MS + 10)
    expect(first()).toBe(name + ' (2)')
    expect(calculateFeasibility).toHaveBeenCalledTimes(1)
  })

  it.each([true, false])('shows the settings link only to an admin when disabled (admin = %s)', async isAdmin => {
    access.isAdmin = isAdmin
    await renderPage(false)
    expect(!!container.querySelector('a[href="/admin/system-settings?tab=features"]')).toBe(isAdmin)
    expect(calculateFeasibility).not.toHaveBeenCalled()
  })
})
