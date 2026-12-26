import { useId } from 'react'

/** Short, mutually exclusive filters. Native radios keep arrow-key navigation. */
export function ChoiceFilter<T extends string>({ label, showLabel, options, value, onChange }: {
    label: string
    showLabel?: boolean
    options: ReadonlyArray<{ value: T; label: string }>
    value: T
    onChange: (value: T) => void
}) {
    const name = useId()
    return (
        <fieldset className="choice-group">
            <legend className={showLabel ? undefined : 'visually-hidden'}>{label}</legend>
            <div className="choice-filter">
                {options.map(option => (
                    <label key={option.value}>
                        <input
                            className="visually-hidden"
                            type="radio"
                            name={name}
                            value={option.value}
                            checked={value === option.value}
                            onChange={() => onChange(option.value)}
                        />
                        <span>{option.label}</span>
                    </label>
                ))}
            </div>
        </fieldset>
    )
}
