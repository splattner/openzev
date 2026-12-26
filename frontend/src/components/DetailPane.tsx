import { useId, useRef, type FocusEvent, type KeyboardEvent, type ReactNode, type Ref } from 'react'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faXmark } from '@fortawesome/free-solid-svg-icons'
import { useTranslation } from 'react-i18next'
import { ActionTooltip } from './ActionTooltip'

type DetailPaneProps = {
    title: string
    /** One quiet line under the title. */
    subtitle?: ReactNode
    /** Something under the line that needs a look (a failed price fetch). */
    notice?: ReactNode
    /** X, and Escape while the pane has focus: leave the pane. */
    onClose: () => void
    /** `brand`: the header in the brand's dark green, as the list's group bands. */
    tone?: 'brand'
    /** The title is where focus lands when the pane is opened on purpose. */
    titleRef?: Ref<HTMLHeadingElement>
    children: ReactNode
}

/**
 * The chrome of a detail pane beside its list (SPEC-2026-10-ui-patterns §6.2,
 * §7.2): a region named by its title, a close button, and the body. Not modal:
 * no `aria-modal`, no focus trap, nothing around it made inert. Lay it out in a
 * `.detail-split` next to a `.detail-split-list`.
 */
export function DetailPane({ title, subtitle, notice, onClose, tone, titleRef, children }: DetailPaneProps) {
    const { t } = useTranslation()
    const titleId = useId()
    const headerRef = useRef<HTMLElement>(null)
    const closeLabel = t('common.close')

    function onKeyDown(event: KeyboardEvent<HTMLElement>) {
        if (event.key !== 'Escape' || event.defaultPrevented) return
        // React bubbles Escape from portalled popups here. Leave it to them.
        if (!event.nativeEvent.composedPath().includes(event.currentTarget)) return
        event.preventDefault()
        onClose()
    }

    function revealBodyFocus({ currentTarget, target }: FocusEvent<HTMLElement>) {
        const header = headerRef.current
        if (!header || header.contains(target) || !currentTarget.contains(target) ||
            !currentTarget.closest('.detail-split[data-layout="narrow"]')) return

        // Native focus scrolling can leave a control under the sticky heading.
        requestAnimationFrame(() => {
            if (document.activeElement !== target) return
            const overlap = header.getBoundingClientRect().bottom - target.getBoundingClientRect().top
            if (overlap > 0) window.scrollBy({ top: -Math.ceil(overlap), behavior: 'instant' })
        })
    }

    return (
        <section className="detail-pane" aria-labelledby={titleId} onKeyDown={onKeyDown} onFocus={revealBodyFocus}>
            <header ref={headerRef} className={`detail-pane-header${tone === 'brand' ? ' detail-pane-header--brand' : ''}`}>
                <div className="detail-pane-heading">
                    <h2 id={titleId} ref={titleRef} tabIndex={-1}>{title}</h2>
                    {subtitle && <p className="detail-pane-meta">{subtitle}</p>}
                    {notice}
                </div>
                <ActionTooltip label={closeLabel}>
                    <button
                        type="button"
                        className="button button-secondary"
                        onClick={onClose}
                        aria-label={closeLabel}
                    >
                        <FontAwesomeIcon icon={faXmark} fixedWidth />
                    </button>
                </ActionTooltip>
            </header>
            {children}
        </section>
    )
}
