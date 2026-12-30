import { act, createElement } from 'react'
import { afterEach, expect, it, vi } from 'vitest'
import { TariffDraftBands } from '../src/features/tariffs/TariffDraftBands'
import { defaultTariffPeriodFormValues, type TariffPeriodFormValues } from '../src/features/tariffs/useTariffForms'
import { renderWithProviders, setInputValue } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))

const cleanups: Array<() => void> = []
afterEach(() => cleanups.splice(0).forEach((cleanup) => cleanup()))

it('keeps server errors visible when the flat schedule controls are hidden', async () => {
    const { container } = await renderWithProviders(createElement(TariffDraftBands, {
        bands: [defaultTariffPeriodFormValues], onChange: vi.fn(), validity: {}, onEditingChange: vi.fn(),
        serverErrors: [{ period_type: ['Invalid schedule'], time_from: ['Start error'], time_to: ['End error'], weekdays: ['Day error'] }],
    }), cleanups)
    await act(async () => container.querySelector<HTMLButtonElement>('.tariff-period-actions button')!.click())
    const editor = container.querySelector('.tariff-draft-band-editor')!
    expect(editor.textContent).not.toContain('pages.tariffs.form.flatBandHint')
    for (const text of ['Invalid schedule', 'Start error', 'End error', 'Day error']) {
        expect(editor.textContent).toContain(text)
    }
})

it('shows only month restrictions for flat bands and drops a previous window when kept', async () => {
    const high = { ...defaultTariffPeriodFormValues, period_type: 'high' as const, price_chf_per_kwh: '0.25',
        time_from: '07:00', time_to: '20:00', weekdays: '0', months: '1,2' }
    const onChange = vi.fn()
    const { container } = await renderWithProviders(createElement(TariffDraftBands, {
        bands: [high], onChange, validity: {}, onEditingChange: vi.fn(),
    }), cleanups)
    await act(async () => container.querySelector<HTMLButtonElement>('.tariff-period-actions button')!.click())
    expect(container.textContent).toContain('pages.tariffs.form.timeFrom')
    expect(container.textContent).toContain('pages.tariffs.form.weekdays')
    const type = container.querySelector('select')!
    await act(async () => {
        type.value = 'flat'
        type.dispatchEvent(new Event('change', { bubbles: true }))
    })
    expect(container.textContent).not.toContain('pages.tariffs.form.timeFrom')
    expect(container.textContent).not.toContain('pages.tariffs.form.weekdays')
    expect(container.textContent).toContain('pages.tariffs.form.months')
    await act(async () => container.querySelector<HTMLButtonElement>('.tariff-draft-band-actions .button-primary')!.click())
    expect(onChange).toHaveBeenCalledWith([{ ...high, period_type: 'flat', time_from: '', time_to: '', weekdays: '' }])
})

it.each(['edit', 'add'])('keeps sibling actions unavailable until Keep or Cancel during %s', async mode => {
    const first = { ...defaultTariffPeriodFormValues, price_chf_per_kwh: '0.3', months: '1,2' }
    const second = { ...first, price_chf_per_kwh: '0.2', months: '3,4' }
    const onChange = vi.fn()
    const { container } = await renderWithProviders(createElement(TariffDraftBands, {
        bands: [first, second], onChange, validity: {}, onEditingChange: vi.fn(),
    }), cleanups)
    const start = () => container.querySelector<HTMLButtonElement>(mode === 'add' ? '.tariff-add-band' : '.tariff-period-actions button')!
    const open = async () => {
        await act(async () => start().click())
        expect(document.activeElement).toBe(container.querySelector('.tariff-draft-band-editor select'))
        const price = container.querySelector<HTMLInputElement>('.tariff-draft-band-editor input[type="number"]')!
        await act(async () => setInputValue(price, '0.41'))
        expect(container.querySelectorAll('.tariff-period-row button')).toHaveLength(0)
        return price
    }
    await open()
    await act(async () => container.querySelector<HTMLButtonElement>('.tariff-draft-band-actions .button-secondary')!.click())
    expect(onChange).not.toHaveBeenCalled()
    expect(document.activeElement).toBe(start())
    const price = await open()
    await act(async () => { price.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true })) })
    const kept = { ...(mode === 'add' ? defaultTariffPeriodFormValues : first), price_chf_per_kwh: '0.41' }
    expect(onChange).toHaveBeenCalledWith(mode === 'add' ? [first, second, kept] : [kept, second])
    expect(document.activeElement).toBe(start())
    expect(container.querySelectorAll('.tariff-period-actions button')).toHaveLength(4)
})

it('lists drafts by season while keeping errors, edits and removals on the submitted band', async () => {
    const winter = { ...defaultTariffPeriodFormValues, billing_mode: 'energy' as const, months: '1,2,3,10,11,12', price_chf_per_kwh: '0.3' }
    const summer = { ...winter, months: '4,5,6,7,8,9', price_chf_per_kwh: '0.2' }
    const onChange = vi.fn()
    const { container } = await renderWithProviders(createElement(TariffDraftBands, {
        bands: [winter, summer], onChange, validity: {}, onEditingChange: vi.fn(),
        serverErrors: [{ price_chf_per_kwh: ['Winter price'] }, {}],
    }), cleanups)
    const rows = container.querySelectorAll('.tariff-period-row')
    expect(rows[1].textContent).toContain('Winter price')
    await act(async () => rows[0].querySelector<HTMLButtonElement>('.button-danger')!.click())
    expect(onChange).toHaveBeenLastCalledWith([winter])
    expect(document.activeElement).toBe(container.querySelector('.tariff-add-band'))

    await act(async () => rows[0].querySelector<HTMLButtonElement>('button:not(.button-danger)')!.click())
    await act(async () => setInputValue(container.querySelector<HTMLInputElement>('.tariff-draft-band-editor input[type="number"]')!, '0.25'))
    await act(async () => [...container.querySelectorAll('button')].find(({ textContent }) => textContent === 'pages.tariffs.form.keepBand')!.click())
    await waitForCondition(() => onChange.mock.calls.length > 1, 'kept band')
    expect(onChange.mock.lastCall![0]).toMatchObject([winter, { months: summer.months, price_chf_per_kwh: '0.25' }])
})

it('adds the band the coverage warning offers to the new tariff’s bands, with its days and months', async () => {
    const summer = '4,5,6,7,8,9'
    const band = (extra: Partial<TariffPeriodFormValues>): TariffPeriodFormValues => ({ ...defaultTariffPeriodFormValues, billing_mode: 'energy', price_chf_per_kwh: '0.2', ...extra })
    const bands = [
        band({ period_type: 'high', time_from: '07:00', time_to: '21:00', weekdays: '0,1,2,3,4', months: summer }),
        band({ period_type: 'low', weekdays: '5,6', months: summer }),
        band({ period_type: 'low', months: '1,2,3,10,11,12' }),
    ]
    const onChange = vi.fn()
    const { container } = await renderWithProviders(createElement(TariffDraftBands, { bands, onChange, validity: {}, onEditingChange: vi.fn() }), cleanups)
    const button = (label: string) => [...container.querySelectorAll('button')].find((candidate) => candidate.textContent === label)!

    await act(async () => button('pages.tariffs.coverage.addBand').click())
    await act(async () => setInputValue(container.querySelector<HTMLInputElement>('.tariff-draft-band-editor input[type="number"]')!, '0.25'))
    await act(async () => button('pages.tariffs.form.keepBand').click())
    await waitForCondition(() => onChange.mock.calls.length > 0, 'kept band')
    expect(onChange.mock.calls[0][0].at(-1)).toMatchObject({
        period_type: 'band', price_chf_per_kwh: '0.25', time_from: '', time_to: '', weekdays: '0,1,2,3,4', months: summer,
    })
})
