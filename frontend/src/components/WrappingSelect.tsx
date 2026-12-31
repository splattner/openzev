import type { ComponentPropsWithoutRef } from 'react'

/** Show the full selected label, keeping the native select and keyboard controls. */
export function WrappingSelect({ selectedLabel, ...props }: ComponentPropsWithoutRef<'select'> & { selectedLabel: string }) {
    return (
        <span className="wrapping-select">
            <select {...props} />
            <span aria-hidden="true">{selectedLabel}</span>
        </span>
    )
}
