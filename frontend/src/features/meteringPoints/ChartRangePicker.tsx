import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faChevronLeft, faChevronRight } from '@fortawesome/free-solid-svg-icons'
import { IconActionButton } from '../../components/IconActionButton'
import type { ChartWindow } from './chartZoom'

export function ChartRangePicker({ range, label, onApply, onCancel }: {
    range: ChartWindow
    label: (index: number) => string
    onApply: (next: ChartWindow) => void
    onCancel: () => void
}) {
    const { t } = useTranslation()
    const [start, setStart] = useState(range.start)
    const [last, setLast] = useState(range.end - 1)

    function endpoint(name: string, value: number, min: number, max: number, change: (index: number) => void) {
        const date = label(value)
        return (
            <div className="metering-endpoint">
                <span>{name} <strong>{date}</strong></span>
                <IconActionButton
                    label={t('pages.meteringData.zoom.earlier', { name })}
                    disabled={value === min}
                    onClick={() => change(value - 1)}
                >
                    <FontAwesomeIcon icon={faChevronLeft} />
                </IconActionButton>
                <input type="range" aria-label={name} aria-valuetext={date}
                    min={min} max={max} value={value} onChange={event => change(event.target.valueAsNumber)} />
                <IconActionButton
                    label={t('pages.meteringData.zoom.later', { name })}
                    disabled={value === max}
                    onClick={() => change(value + 1)}
                >
                    <FontAwesomeIcon icon={faChevronRight} />
                </IconActionButton>
            </div>
        )
    }

    return (
        <form className="metering-picker" onSubmit={event => {
            event.preventDefault()
            onApply({ start, end: last + 1 })
        }} onKeyDown={event => { if (event.key === 'Escape') onCancel() }}>
            {endpoint(t('pages.meteringData.zoom.start'), start, range.start, last - 1, setStart)}
            {endpoint(t('pages.meteringData.zoom.end'), last, start + 1, range.end - 1, setLast)}
            <div className="metering-zoom-actions">
                <button type="button" className="button button-secondary" onClick={onCancel}>{t('common.cancel')}</button>
                <button type="submit" className="button button-primary">{t('pages.meteringData.zoom.apply')}</button>
            </div>
        </form>
    )
}
