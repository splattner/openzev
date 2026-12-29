import { cloneElement, useEffect, useRef, useState, type HTMLAttributes, type ReactElement } from 'react'
import { Tooltip } from '@mantine/core'

function useTouchLabel(
    enabled: boolean,
    props: HTMLAttributes<HTMLElement>,
    show: (target: HTMLElement | null) => void,
): HTMLAttributes<HTMLElement> {
    const hold = useRef<{ pointerId: number; timer: number } | null>(null)
    const held = useRef(false)
    useEffect(() => () => {
        window.clearTimeout(hold.current?.timer)
        hold.current = null
        held.current = false
    }, [enabled])

    function endHold(pointerId: number) {
        if (hold.current?.pointerId !== pointerId) return
        window.clearTimeout(hold.current.timer)
        hold.current = null
        show(null)
    }

    return {
        onPointerDown(event) {
            props.onPointerDown?.(event)
            if (!event.isPrimary || hold.current) return
            held.current = false
            if (event.pointerType !== 'touch' || event.defaultPrevented) return
            const element = event.currentTarget
            const timer = window.setTimeout(() => {
                held.current = true
                show(element)
            }, 450)
            hold.current = { pointerId: event.pointerId, timer }
        },
        onPointerUp(event) {
            props.onPointerUp?.(event)
            endHold(event.pointerId)
        },
        onPointerCancel(event) {
            props.onPointerCancel?.(event)
            endHold(event.pointerId)
        },
        onClickCapture(event) {
            // A hold inspects the label. Consume its click but keep keyboard activation.
            if (held.current && event.detail > 0) {
                held.current = false
                event.preventDefault()
                event.stopPropagation()
                return
            }
            props.onClickCapture?.(event)
        },
    }
}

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

    const touch = useTouchLabel(enabled, children.props, setHovered)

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
                ...touch,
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
                    if (event.pointerType === 'touch') return
                    if (event.relatedTarget instanceof Element && event.relatedTarget.closest('.action-tooltip')) return
                    setHovered(null)
                },
            })}
            {target && (
                <Tooltip
                    target={target} label={label} opened multiline interactive
                    portalProps={{ target: target.closest<HTMLElement>('.dialog-scrim') ?? undefined }}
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
