import { faChevronDown } from '@fortawesome/free-solid-svg-icons'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import type { MouseEvent } from 'react'
import { IconActionButton } from './IconActionButton'

/** Leave clicks on controls, portalled menus and text selection to the browser. */
export function toggleOnRowClick(onToggle: () => void) {
    return (event: MouseEvent<HTMLTableRowElement>) => {
        const { currentTarget, target } = event
        if (!(target instanceof Element) || !currentTarget.contains(target)) return
        if (target.closest('a, button, input, label, select, [role="menu"]') || window.getSelection()?.toString()) return
        onToggle()
    }
}

export function RowExpansionButton({ label, expanded, detailId, onToggle, className }: {
    label: string
    expanded: boolean
    detailId: string
    onToggle: () => void
    className?: string
}) {
    return (
        <IconActionButton
            className={className ? `${className} disclosure-toggle` : 'disclosure-toggle'}
            aria-expanded={expanded}
            aria-controls={expanded ? detailId : undefined}
            label={label}
            onClick={onToggle}
        >
            <FontAwesomeIcon icon={faChevronDown} className="disclosure-toggle-icon" fixedWidth />
        </IconActionButton>
    )
}
