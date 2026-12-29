import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

export type NoticeTone = 'error' | 'warning'

export type NoticeProps = {
    tone: NoticeTone
    children: ReactNode
    /** Override the default live-region role. */
    role?: 'alert' | 'status'
    /** Public invoices use the document's language for the retry action. */
    language?: string
    onRetry?: () => void
    isRetrying?: boolean
    /** Use when the error removes the control that had focus. */
    focusRetryIfLost?: boolean
    /** Other actions beside the message (not a retry): an admin's way to undo what the notice reports. */
    actions?: ReactNode
}

const NOTICE_CLASS: Record<NoticeTone, string> = {
    error: 'card error-banner',
    warning: 'warning-banner',
}

function focusIfLost(button: HTMLButtonElement | null) {
    if (document.activeElement === document.body) button?.focus()
}

export function Notice({ tone, children, role, language, onRetry, isRetrying, focusRetryIfLost, actions }: NoticeProps) {
    const { t } = useTranslation(undefined, { lng: language })
    return (
        <div
            className={`${NOTICE_CLASS[tone]}${onRetry || actions ? ' notice--retry' : ''}`}
            role={role ?? (tone === 'error' ? 'alert' : 'status')}
        >
            {children}
            {actions && <div className="actions-row">{actions}</div>}
            {onRetry && (
                <div className="actions-row">
                    <button
                        ref={focusRetryIfLost ? focusIfLost : undefined}
                        type="button"
                        className="button button-secondary button-compact"
                        onClick={onRetry}
                        disabled={isRetrying}
                        aria-busy={isRetrying || undefined}
                    >
                        {t(isRetrying ? 'common.loading' : 'common.retry')}
                    </button>
                </div>
            )}
        </div>
    )
}

/** Keep cached content visible when a refresh fails. */
export function QueryErrorNotice({ query, messageKey, hasContent = query.data !== undefined, beforeRetry }: {
    query: { data: unknown; isFetching: boolean; refetch: () => Promise<unknown> }
    messageKey: string
    hasContent?: boolean
    beforeRetry?: () => void
}) {
    const { t } = useTranslation()
    function retry() {
        beforeRetry?.()
        void query.refetch()
    }
    return (
        <Notice tone={hasContent ? 'warning' : 'error'} onRetry={retry} isRetrying={query.isFetching}>
            {t(hasContent ? 'common.refreshError' : messageKey)}
        </Notice>
    )
}
