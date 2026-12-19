import { cloneElement, useEffect, useState, type HTMLAttributes, type ReactElement } from 'react'
import { Tooltip } from '@mantine/core'

/** Only for a visual copy of the action's accessible name. */
export function ActionTooltip({ label, disabled, children }: {
    label?: string
    disabled?: boolean
    children: ReactElement<HTMLAttributes<HTMLElement>>
}) {
    const [focused, setFocused] = useState<HTMLElement | null>(null)
    const [hovered, setHovered] = useState<HTMLElement | null>(null)
    const target = hovered ?? focused
    const enabled = !disabled && !!label

    useEffect(() => {
        if (!target) return
        function dismiss() {
            setHovered(null)
            setFocused(null)
        }
        if (!enabled) return dismiss()

        // F2 hides just the label. Leave Escape to the popup, form or pane.
        function onKeyDown(event: KeyboardEvent) {
            if (event.key === 'Escape' || event.key === 'F2') dismiss()
            if (event.key === 'Tab') setHovered(null)
        }
        const doc = target.ownerDocument
        doc.addEventListener('keydown', onKeyDown, true)
        return () => doc.removeEventListener('keydown', onKeyDown, true)
    }, [target, enabled])

    if (!enabled) return children

    // Target mode leaves the control's name and any separate description intact.
    return (
        <>
            {cloneElement(children, {
                onFocus(event) {
                    children.props.onFocus?.(event)
                    if (event.currentTarget.matches(':focus-visible')) setFocused(event.currentTarget)
                },
                onBlur(event) {
                    children.props.onBlur?.(event)
                    setFocused(null)
                },
                onPointerEnter(event) {
                    children.props.onPointerEnter?.(event)
                    if (event.pointerType !== 'touch') setHovered(event.currentTarget)
                },
                onPointerLeave(event) {
                    children.props.onPointerLeave?.(event)
                    if (event.relatedTarget instanceof Element && event.relatedTarget.closest('.action-tooltip')) return
                    setHovered(null)
                },
            })}
            {target && (
                <Tooltip
                    target={target} label={label} opened multiline interactive
                    className="action-tooltip" aria-hidden="true" data-hovered={hovered ? true : undefined}
                    onPointerEnter={() => setHovered(target)}
                    onPointerLeave={({ relatedTarget }) => {
                        if (relatedTarget instanceof Node && target.contains(relatedTarget)) return
                        setHovered(null)
                    }}
                />
            )}
        </>
    )
}
