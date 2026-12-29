import { createSortedRowModel, rowSortingFeature, tableFeatures, useTable, type SortingState } from '@tanstack/react-table'
import { createContext, useContext, useLayoutEffect, useMemo, useRef, useState, type HTMLAttributes, type ThHTMLAttributes } from 'react'
import { useTranslation } from 'react-i18next'

const features = tableFeatures({ rowSortingFeature, sortedRowModel: createSortedRowModel() })

type SortValue = string | number | null | undefined
const CardLayoutContext = createContext(false)

type CardOrder<K extends string> = K | `-${K}` | undefined
type CardSorting<K extends string> = {
    labels: Record<K, string>
    ordering: string | undefined
    onOrder: (ordering: CardOrder<NoInfer<K>>) => void
}

function preserveSortFocus(control: HTMLSelectElement | HTMLButtonElement | null) {
    if (!control) return
    return () => {
        if (document.activeElement !== control) return
        const sheet = control.closest('.invoice-rows')
        const header = control.closest('th')
        // Ordinary tables have no replacement selector to wait for.
        if (!sheet) {
            header?.focus()
            return
        }
        // Strict Mode also runs this cleanup while the control is still mounted.
        queueMicrotask(() => {
            if (control.isConnected || document.activeElement !== document.body) return
            const target = header
                ? sheet.querySelector<HTMLSelectElement>('.table-card-sort select') ?? header
                : sheet.querySelector<HTMLElement>('th[aria-sort] button') ?? sheet.querySelector('table')
            if (target?.isConnected) target.focus()
        })
    }
}

function CardSort<K extends string>({ labels, ordering, onOrder, group }: CardSorting<K> & { group?: string }) {
    const { t } = useTranslation()
    return (
        <label className="table-card-sort">
            <span>{t('common.sort.by')}{group && <span className="visually-hidden"> ({group})</span>}</span>
            <select ref={preserveSortFocus} value={ordering ?? ''}
                onChange={event => onOrder((event.target.value || undefined) as CardOrder<K>)}>
                <option value="">{t('common.sort.default')}</option>
                {Object.entries<string>(labels).flatMap(([id, column]) => [
                    <option key={id} value={id}>{t('common.sort.ascending', { column })}</option>,
                    <option key={`-${id}`} value={`-${id}`}>{t('common.sort.descending', { column })}</option>,
                ])}
            </select>
        </label>
    )
}

/** One container query and one order for the whole sheet, including grouped tables. */
export function ResponsiveTableSheet<K extends string>({ sort, sortGroup, children, className, ...props }: HTMLAttributes<HTMLDivElement> & {
    sort: CardSorting<K> | undefined
    sortGroup?: string
}) {
    const sheet = useRef<HTMLDivElement>(null)
    const [cardLayout, setCardLayout] = useState(false)

    useLayoutEffect(() => {
        const container = sheet.current!
        const measure = () => {
            const head = container.querySelector('.responsive-table-head')
            setCardLayout(!!head && getComputedStyle(head).getPropertyValue('--table-card-layout').trim() === '1')
        }
        measure()
        if (typeof ResizeObserver === 'undefined') {
            // shortcut: without ResizeObserver, only viewport changes refresh; add a polyfill if legacy container resizing is required.
            window.addEventListener('resize', measure)
            return () => window.removeEventListener('resize', measure)
        }
        const observer = new ResizeObserver(measure)
        observer.observe(container)
        return () => observer.disconnect()
    }, [])

    return (
        <div {...props} ref={sheet} className={`table-card invoice-rows ${className ?? ''}`}>
            {cardLayout && sort && <CardSort {...sort} group={sortGroup} />}
            <CardLayoutContext.Provider value={cardLayout}>{children}</CardLayoutContext.Provider>
        </div>
    )
}

export function ResponsiveTableHead({ children, ...props }: HTMLAttributes<HTMLTableSectionElement>) {
    const cardLayout = useContext(CardLayoutContext)
    return <thead {...props} className={`responsive-table-head ${props.className ?? ''}`} data-card-layout={cardLayout}>{children}</thead>
}

export function SortableHeader({ direction, onSort, primary = true, children, ...props }: ThHTMLAttributes<HTMLTableCellElement> & {
    direction?: 'asc' | 'desc' | false
    onSort?: (event: unknown) => void
    primary?: boolean
}) {
    const cardLayout = useContext(CardLayoutContext)
    return (
        <th {...props} className={`sortable-header ${props.className ?? ''}`} tabIndex={-1} aria-sort={onSort && primary && direction ? (direction === 'asc' ? 'ascending' : 'descending') : undefined}>
            {onSort && !cardLayout ? (
                <button type="button" ref={preserveSortFocus} className="data-table-sort" onClick={onSort}>
                    {children}<span aria-hidden="true">{direction === 'asc' ? '▲' : direction === 'desc' ? '▼' : ''}</span>
                </button>
            ) : children}
        </th>
    )
}

type SortableRow = { getValue: <TValue>(columnId: string) => TValue }

/** The default sort of every table column: numbers by value, text in the app language's order (`Group 2` before `Group 10`). */
export function useColumnSort() {
    const { i18n } = useTranslation()
    return useMemo(() => {
        const collator = new Intl.Collator(i18n?.language, { numeric: true })
        return (left: SortableRow, right: SortableRow, id: string) => {
            const a = left.getValue<SortValue>(id)
            const b = right.getValue<SortValue>(id)
            return typeof a === 'number' && typeof b === 'number' ? a - b : collator.compare(String(a ?? ''), String(b ?? ''))
        }
    }, [i18n?.language])
}

/** Sorting for tables whose selectable rows, detail rows or card layouts need their own markup. */
export function useTableSorting<T extends Record<string, any>, K extends string>(data: readonly T[], accessors: Record<K, (row: T) => SortValue>) {
    const [sorting, setSorting] = useState<SortingState>([])
    const sortFn = useColumnSort()
    // Lookup-backed accessors can change while the original rows stay the same.
    const rows = [...data]
    const table = useTable({
        features,
        data: rows,
        columns: Object.entries<(row: T) => SortValue>(accessors).map(([id, accessor]) => ({
            id,
            accessorFn: (row: T) => {
                const value = accessor(row)
                return typeof value === 'number' && !Number.isFinite(value) ? undefined : value ?? undefined
            },
        })),
        defaultColumn: { sortUndefined: 'last', sortFn },
        state: { sorting },
        onSortingChange: setSorting,
        enableMultiSort: false,
        autoResetAll: false,
    })
    const active = sorting[0]
    return {
        rows: table.getRowModel().rows.map(row => row.original),
        cardSort: (labels: Record<K, string>, enabled = data.length > 1): CardSorting<K> | undefined => enabled ? {
            labels,
            ordering: active && `${active.desc ? '-' : ''}${active.id}`,
            onOrder: order => setSorting(order ? [{ id: order.replace(/^-/, ''), desc: order.startsWith('-') }] : []),
        } : undefined,
        header: (id: K, rowCount = data.length) => ({
            direction: table.getColumn(id)?.getIsSorted(),
            onSort: rowCount > 1 ? table.getColumn(id)?.getToggleSortingHandler() : undefined,
        }),
    }
}
