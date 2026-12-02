import { useTranslation } from 'react-i18next'

interface TablePaginationFooterProps {
    /** Zero-based index of the page shown. */
    pageIndex: number
    pageSize: number
    /** Rows across all pages (after filtering). */
    rowCount: number
    onPrevious: () => void
    onNext: () => void
}

/** Range label and prev/next paging for a table whose caller owns the page
 *  state. Renders nothing for a single page — its buttons would stay disabled. */
export function TablePaginationFooter({ pageIndex, pageSize, rowCount, onPrevious, onNext }: TablePaginationFooterProps) {
    const { t } = useTranslation()
    const pageCount = Math.ceil(rowCount / pageSize)
    if (pageCount <= 1) return null

    return (
        <div className="data-table-footer actions-row actions-row-end muted">
            <span aria-live="polite">
                {t('common.pagination.range', {
                    from: pageIndex * pageSize + 1,
                    to: Math.min((pageIndex + 1) * pageSize, rowCount),
                    total: rowCount,
                })}
            </span>
            <span className="flex-1" />
            <button
                className="button button-secondary button-compact"
                type="button"
                aria-label={t('common.pagination.previous')}
                onClick={onPrevious}
                disabled={pageIndex === 0}
            >
                ‹
            </button>
            <span>{pageIndex + 1} / {pageCount}</span>
            <button
                className="button button-secondary button-compact"
                type="button"
                aria-label={t('common.pagination.next')}
                onClick={onNext}
                disabled={pageIndex >= pageCount - 1}
            >
                ›
            </button>
        </div>
    )
}
