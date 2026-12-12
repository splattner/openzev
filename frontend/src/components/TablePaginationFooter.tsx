import { useId, useLayoutEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { IconActionButton } from './IconActionButton'
import { IconSvg } from './IconSvg'

interface TablePaginationFooterProps {
    /** Zero-based index of the page shown. */
    pageIndex: number
    pageSize: number
    /** Rows across all pages (after filtering). */
    rowCount: number
    loading?: boolean
    onPageChange: (pageIndex: number) => void
}

export function TablePaginationFooter({ pageIndex, pageSize, rowCount, loading = false, onPageChange }: TablePaginationFooterProps) {
    const { t } = useTranslation()
    const pageCount = Math.ceil(rowCount / pageSize)
    if (pageCount <= 1) return null

    return (
        <div className="data-table-footer">
            <span className="muted" aria-live="polite" aria-atomic="true">
                {t('common.pagination.range', {
                    from: pageIndex * pageSize + 1,
                    to: Math.min((pageIndex + 1) * pageSize, rowCount),
                    total: rowCount,
                })}
                {loading && ` · ${t('common.loading')}`}
            </span>
            <div className="table-page-controls" aria-busy={loading}>
                <IconActionButton
                    label={t('common.pagination.previous')}
                    onClick={loading ? undefined : () => onPageChange(pageIndex - 1)}
                    aria-disabled={loading || undefined}
                    disabled={pageIndex === 0}
                >
                    <IconSvg path="m15 18-6-6 6-6" />
                </IconActionButton>
                {pageCount === 2
                    ? <span>{pageIndex + 1} / {pageCount}</span>
                    : <PageNumber page={pageIndex + 1} total={pageCount} loading={loading} onPageChange={onPageChange} />}
                <IconActionButton
                    label={t('common.pagination.next')}
                    onClick={loading ? undefined : () => onPageChange(pageIndex + 1)}
                    aria-disabled={loading || undefined}
                    disabled={pageIndex >= pageCount - 1}
                >
                    <IconSvg path="m9 18 6-6-6-6" />
                </IconActionButton>
            </div>
        </div>
    )
}

/** Explicit commit avoids nested forms and a server request per digit. */
function PageNumber({ page, total, loading, onPageChange }: {
    page: number
    total: number
    loading: boolean
    onPageChange: (pageIndex: number) => void
}) {
    const { t } = useTranslation()
    const input = useRef<HTMLInputElement>(null)
    const errorId = useId()
    const [draft, setDraft] = useState<string | null>(null)
    const [attempted, setAttempted] = useState(false)
    const value = draft?.trim() ?? String(page)
    const target = Number(value)
    const valid = /^\d+$/.test(value) && target > 0 && target <= total
    const invalid = attempted && !valid

    useLayoutEffect(() => {
        if (invalid) document.getElementById(errorId)?.scrollIntoView?.({ block: 'nearest' })
    }, [invalid, errorId])

    function reset() {
        setDraft(null)
        setAttempted(false)
    }

    function jump() {
        if (loading) return
        // Go disappears on commit, including when activated by keyboard.
        input.current?.focus()
        if (!valid) {
            setAttempted(true)
            return
        }
        reset()
        if (target !== page) onPageChange(target - 1)
    }

    return (
        <div
            className="table-page-number"
            onBlur={event => {
                if (!event.currentTarget.contains(event.relatedTarget)) reset()
            }}
            onKeyDown={event => {
                if (event.key === 'Escape' && draft !== null) {
                    event.preventDefault()
                    reset()
                    input.current?.focus()
                }
            }}
        >
            <input
                ref={input}
                type="text"
                inputMode="numeric"
                enterKeyHint="go"
                autoComplete="off"
                aria-label={t('common.pagination.pageNumber', { total })}
                aria-invalid={invalid}
                aria-describedby={invalid ? errorId : undefined}
                readOnly={loading}
                size={Math.max(2, String(total).length)}
                value={draft ?? String(page)}
                onFocus={event => event.currentTarget.select()}
                onChange={event => setDraft(event.target.value)}
                onKeyDown={event => {
                    if (event.key === 'Enter') {
                        event.preventDefault()
                        jump()
                    }
                }}
            />
            {draft !== null && (!valid || target !== page) ? (
                <button
                    type="button"
                    className="button button-primary button-compact"
                    onMouseDown={event => event.preventDefault()}
                    onClick={jump}
                >
                    {t('common.pagination.go')}
                </button>
            ) : <span aria-hidden="true">/ {total}</span>}
            <span id={errorId} className="page-range-error" role="status">
                {invalid && t('common.pagination.invalidPage', { total })}
            </span>
        </div>
    )
}
