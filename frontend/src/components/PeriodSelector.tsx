import { useMemo, useState } from 'react'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import {
    faArrowLeft,
    faArrowRight,
    faCalendarDays,
    faChevronDown,
    faChevronLeft,
    faChevronRight,
} from '@fortawesome/free-solid-svg-icons'
import { Popover } from '@mantine/core'
import { DatePicker } from '@mantine/dates'
import { ActionTooltip } from './ActionTooltip'
import { useTranslation } from 'react-i18next'
import { formatShortDate, useAppSettings } from '../lib/appSettings'
import {
    type BillingInterval,
    type BillingRange as PeriodRange,
    adjacentBillingPeriod,
    billingPeriodName,
    billingPeriodsOfYear,
    billingPeriodContaining,
    isBillingAlignedPeriod,
    recentBillingPeriods,
    shiftBillingPeriod,
} from '../lib/billingPeriod'
import { QUICK_PRESETS, quickRangeToDates } from '../lib/dateRangePresets'
import { useBusinessDate } from '../lib/useBusinessDate'
import type { AppSettings } from '../types/api'
import { Badge } from './Badge'
import { IssueText } from './IssueText'

type Preset = {
    id: string
    label: string
    range: PeriodRange
    hint?: string
}

type PeriodSelectorProps = {
    interval: BillingInterval
    from: string
    to: string
    onChange: (next: PeriodRange) => void
    /** Rendered above the date range, e.g. the ZEV name on the invoices page. */
    title?: string
    /** When false, only whole billing periods are offered — no calendar. */
    allowCustomRange?: boolean
    /** Anchor the menu to the same business date as the calling page. */
    currentPeriod?: PeriodRange
    /** Replace billing shortcuts for views with a smaller reporting window. */
    shortcuts?: Preset[]
    /** Distinguish coincident shortcuts. null means an explicit custom range. */
    activeShortcut?: string | null
    onShortcut?: (range: PeriodRange, id: string) => void
    /** Override navigation even when a rolling range happens to span a billing period. */
    stepRange?: (direction: -1 | 1) => PeriodRange
    onStep?: (next: PeriodRange) => void
    /** Community start (aligned floor): the previous button stops here. */
    minFrom?: string
    /** Named period with accessible stepping chevrons. */
    compact?: boolean
}

function formatRange({ from, to }: PeriodRange, settings: AppSettings) {
    return `${formatShortDate(from, settings)} – ${formatShortDate(to, settings)}`
}

/** How many past billing periods to offer when the calendar is disabled. */
const PAST_BILLING_PERIODS = 5

// Mantine focuses the range start with preventScroll. Keep keyboard focus
// visible on entry and resize without scrolling the page.
function keepPickerFocusVisible(picker: HTMLDivElement | null) {
    if (!picker) return
    const reveal = () => {
        const control = picker.querySelector(':focus-visible')
        if (!control) return
        const top = picker.getBoundingClientRect().top + picker.clientTop
        const rect = control.getBoundingClientRect()
        if (rect.top < top || rect.bottom > top + picker.clientHeight) {
            picker.scrollTop += rect.top - top - (picker.clientHeight - rect.height) / 2
        }
    }
    picker.addEventListener('focusin', reveal)
    const resize = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(reveal)
    resize?.observe(picker)
    return () => {
        picker.removeEventListener('focusin', reveal)
        resize?.disconnect()
    }
}

export function PeriodSelector({
    interval,
    from,
    to,
    onChange,
    title,
    allowCustomRange = true,
    currentPeriod,
    shortcuts,
    activeShortcut,
    onShortcut,
    stepRange,
    onStep = onChange,
    minFrom,
    compact = false,
}: PeriodSelectorProps) {
    const { t, i18n } = useTranslation()
    const { settings } = useAppSettings()
    const today = useBusinessDate()

    const [opened, setOpened] = useState(false)
    const [draft, setDraft] = useState<[string | null, string | null] | null>(null)

    const previousLabel = t('pages.invoices.prevPeriod')
    const nextLabel = t('pages.invoices.nextPeriod')
    const locale = i18n.resolvedLanguage || i18n.language

    // Prev stops at the community's earliest billable period — never a pre-start range.
    // Custom ranges step only when a view supplies a shift. Whole-period selectors step from any
    // range to the nearest whole period, so a range carried over from another
    // community's interval never strands the chevrons.
    const aligned = isBillingAlignedPeriod(from, to, interval)
    const canStep = !!from && (aligned || !allowCustomRange || !!stepRange)
    const step = (direction: -1 | 1) => stepRange ? stepRange(direction) : allowCustomRange
        ? shiftBillingPeriod(from, interval, direction)
        : adjacentBillingPeriod(from, interval, direction)
    const previous = canStep ? step(-1) : null
    const canGoPrevious = !!previous && (!minFrom || previous.from >= minFrom)

    const presets = useMemo<Preset[]>(() => {
        if (shortcuts && allowCustomRange) return shortcuts
        const current = currentPeriod ?? billingPeriodContaining(interval, today)

        if (!allowCustomRange) {
            // Invoices bill whole periods, so offer recent ones instead of a
            // calendar — none predating the community's first period.
            return recentBillingPeriods(interval, current, PAST_BILLING_PERIODS, minFrom).map((range, index) => {
                const dates = formatRange(range, settings)
                const currentHint = index === 0 ? t('common.periodSelector.currentPeriod') : undefined
                return {
                    id: range.from,
                    label: compact ? billingPeriodName(range.from, range.to, locale) : dates,
                    hint: compact ? [dates, currentHint].filter(Boolean).join(' · ') : currentHint,
                    range,
                }
            })
        }

        return [
            { id: 'current', label: t('common.periodSelector.currentPeriod'), range: current },
            ...QUICK_PRESETS.map(({ preset, labelKey }) => ({
                id: preset,
                label: t(`common.periodSelector.${labelKey}`),
                range: quickRangeToDates(preset, today),
            })),
        ]
    }, [today, interval, allowCustomRange, currentPeriod, shortcuts, minFrom, t, settings, compact, locale])

    // A compact trigger names whole periods; anything else keeps its dates.
    const currentPreset = presets.find(({ range, id }) => range.from === from && range.to === to
        && (activeShortcut === undefined || activeShortcut === id))
    const shortcut = allowCustomRange && shortcuts && currentPreset
    const named = compact && aligned
    const year = from.slice(0, 4)
    const sizingNames = useMemo(() => named
        ? billingPeriodsOfYear(`${year}-01-01`, interval).map(period => billingPeriodName(period.from, period.to, locale))
        : [], [named, year, interval, locale])
    const triggerText = named ? (
        <span className="period-selector-text">
            <span className="period-selector-range">
                <FontAwesomeIcon icon={faCalendarDays} fixedWidth aria-hidden="true" />
                {/* Every name of the year shares one grid cell, so the trigger
                    keeps the widest one's width and the chevrons stay put. */}
                <span className="period-selector-name">
                    <span>{billingPeriodName(from, to, locale)}</span>
                    {sizingNames.map((name) => (
                        <span key={name} className="period-selector-name-sizer" aria-hidden="true">
                            {name}
                        </span>
                    ))}
                </span>
            </span>
        </span>
    ) : (
        <span className="period-selector-text">
            {title && <span className="period-selector-title">{title}</span>}
            <span className="period-selector-range">
                {from && to ? formatRange({ from, to }, settings) : '—'}
            </span>
            {shortcut ? (
                <Badge tone="info">{shortcut.label}</Badge>
            ) : aligned ? (
                <span className="muted period-selector-interval">
                    <span className="period-selector-interval-label">{t('pages.invoices.billingInterval')}{' '}</span>
                    {t(`pages.zevs.billingIntervals.${interval}`)}
                </span>
            ) : compact ? (
                // Whole periods are all this selector offers: anything else
                // came from a link and is not one of the community's periods.
                <IssueText tone="warning">{t('common.periodSelector.notBillingPeriod')}</IssueText>
            ) : (
                <Badge tone="info">{t('common.periodSelector.custom')}</Badge>
            )}
        </span>
    )

    function apply(next: PeriodRange, id?: string) {
        if (id && onShortcut) onShortcut(next, id)
        else onChange(next)
        setOpened(false)
    }

    function openPopover() {
        setDraft(null)
        setOpened((wasOpen) => !wasOpen)
    }

    return (
        <div className={compact ? 'period-selector period-selector--compact' : 'period-selector'}>
            <ActionTooltip label={previousLabel} disabled={!canGoPrevious}>
                <button
                    className="button button-secondary period-selector-step"
                    type="button"
                    onClick={() => previous && onStep(previous)}
                    disabled={!canGoPrevious}
                    aria-label={previousLabel}
                >
                    <FontAwesomeIcon icon={compact ? faChevronLeft : faArrowLeft} fixedWidth />
                </button>
            </ActionTooltip>

            <Popover
                opened={opened}
                onChange={setOpened}
                position="bottom"
                preventPositionChangeWhenVisible={false}
                middlewares={{ flip: { padding: 5 }, size: { padding: 5 } }}
                withinPortal
                trapFocus
                returnFocus
                shadow="md"
            >
                <Popover.Target>
                    <button
                        className="period-selector-trigger"
                        type="button"
                        onClick={openPopover}
                        disabled={!from}
                        title={named ? formatRange({ from, to }, settings) : undefined}
                    >
                        {triggerText}
                        <FontAwesomeIcon
                            icon={faChevronDown}
                            className="period-selector-caret"
                            data-open={opened || undefined}
                        />
                    </button>
                </Popover.Target>

                <Popover.Dropdown className="period-selector-dropdown" ref={keepPickerFocusVisible}>
                    <div className="period-selector-presets">
                        {presets.map((preset) => {
                            const active = preset === currentPreset
                            return (
                                <button
                                    key={preset.id}
                                    className={`period-selector-preset${active ? ' active' : ''}`}
                                    type="button"
                                    aria-current={active || undefined}
                                    onClick={() => apply(preset.range, preset.id)}
                                >
                                    {preset.label}
                                    {preset.hint && <small>{preset.hint}</small>}
                                </button>
                            )
                        })}
                    </div>

                    {allowCustomRange && (
                        <DatePicker
                            type="range"
                            defaultDate={from}
                            allowSingleDateInRange={!!shortcuts}
                            value={draft ?? [from || null, to || null]}
                            onChange={([nextFrom, nextTo]) => {
                                setDraft([nextFrom, nextTo])
                                // Mantine reports the range twice: once with only the start set.
                                if (nextFrom && nextTo) {
                                    apply({ from: nextFrom, to: nextTo })
                                }
                            }}
                        />
                    )}
                </Popover.Dropdown>
            </Popover>

            <ActionTooltip label={nextLabel} disabled={!canStep}>
                <button
                    className="button button-secondary period-selector-step"
                    type="button"
                    onClick={() => onStep(step(1))}
                    disabled={!canStep}
                    aria-label={nextLabel}
                >
                    <FontAwesomeIcon icon={compact ? faChevronRight : faArrowRight} fixedWidth />
                </button>
            </ActionTooltip>
        </div>
    )
}
