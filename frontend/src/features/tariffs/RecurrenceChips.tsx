import { useId } from 'react'
import { Chip } from '@mantine/core'
import { recurrenceValue, selectedRecurrence } from './recurrence'

type RecurrenceChipsProps = {
  label: string
  hint: string
  /** The stored mask: comma-separated numbers, blank meaning every option. */
  value: string
  onChange: (next: string) => void
  options: Array<{ value: number; label: string }>
  /** Columns to lay the chips out in — 7 for weekdays, 6 for months. */
  columns: number
}

/**
 * A blank restriction selects every weekday or month. Fixed columns prevent wider selected chips
 * from moving their neighbours. Label the group with aria-labelledby so the caption applies to
 * every choice without relying on a legend inside the grid.
 */
export function RecurrenceChips({ label, hint, value, onChange, options, columns }: RecurrenceChipsProps) {
  const labelId = useId()
  const selected = selectedRecurrence(value, options.map((option) => option.value))

  function handleChange(next: string[]) {
    const stored = recurrenceValue(next, options.length)
    // Ignore attempts to deselect the last option.
    if (stored !== null) onChange(stored)
  }

  return (
    <div className="recurrence-field grid-span-full" role="group" aria-labelledby={labelId}>
      <span id={labelId}>{label}</span>
      <Chip.Group multiple value={selected} onChange={handleChange}>
        <div
          className="recurrence-chips"
          style={{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` }}
        >
          {options.map((option) => (
            <Chip
              key={option.value}
              value={String(option.value)}
              size="sm"
              radius="sm"
              classNames={{ label: 'recurrence-chip', input: 'recurrence-chip-input' }}
            >
              {option.label}
            </Chip>
          ))}
        </div>
      </Chip.Group>
      <small className="muted">{hint}</small>
    </div>
  )
}
