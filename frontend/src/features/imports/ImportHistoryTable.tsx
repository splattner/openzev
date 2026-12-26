import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faPlus, faTrash } from '@fortawesome/free-solid-svg-icons'
import { useTranslation } from 'react-i18next'
import { DataTable, type ColumnDef, type ColumnFiltersState } from '../../components/DataTable'
import { Toolbar } from '../../components/Toolbar'
import { EmptyState, type EmptyStateAction } from '../../components/EmptyState'

interface ImportHistoryTableProps<T extends Record<string, any>> {
    rows: T[]
    columns: ColumnDef<T, unknown>[]
    getRowId: (row: T) => string
    filters: ColumnFiltersState
    onFiltersChange: (filters: ColumnFiltersState) => void
    onNewImport?: () => void
    onDeleteImports?: () => void
}

export function ImportHistoryTable<T extends Record<string, any>>({ rows, columns, getRowId, filters, onFiltersChange, onNewImport, onDeleteImports }: ImportHistoryTableProps<T>) {
    const { t } = useTranslation()
    const filenameFilter = filters.find((filter) => filter.id === 'filename')?.value as string | undefined ?? ''
    const sourceFilter = filters.find((filter) => filter.id === 'source')?.value as string | undefined ?? ''

    const showSourceFilter = sourceFilter !== '' || rows.some(row => row.source !== rows[0].source)

    function setFilter(id: string, value: string) {
        const next = filters.filter((filter) => filter.id !== id)
        if (value) next.push({ id, value })
        onFiltersChange(next)
    }

    if (rows.length === 0) {
        const filterActions: EmptyStateAction[] = filters.length
            ? [{ labelKey: 'common.clearFilter', onClick: () => onFiltersChange([]), variant: 'secondary' }]
            : []
        return (
            <EmptyState
                titleKey="pages.imports.emptyState.title"
                descriptionKey="pages.imports.emptyState.description"
                actions={onNewImport ? [
                    { labelKey: 'pages.imports.actions.newImport', onClick: onNewImport, variant: 'primary', icon: faPlus },
                    ...filterActions,
                ] : filterActions}
            />
        )
    }

    return (
        <>
            <div className="page-toolbar">
                <Toolbar actions={(onNewImport || onDeleteImports) && (
                    <div className="actions-row actions-row-wrap">
                        {onNewImport && (
                            <button type="button" className="button button-primary" onClick={onNewImport}>
                                <FontAwesomeIcon icon={faPlus} fixedWidth />
                                {t('pages.imports.actions.newImport')}
                            </button>
                        )}
                        {onDeleteImports && (
                            <button type="button" className="button button-secondary button-destructive" onClick={onDeleteImports}>
                                <FontAwesomeIcon icon={faTrash} fixedWidth />
                                {t('pages.imports.actions.deleteImports')}
                            </button>
                        )}
                    </div>
                )}>
                    <div className="list-filters">
                        <input
                            type="search"
                            value={filenameFilter}
                            onChange={(event) => setFilter('filename', event.target.value)}
                            placeholder={t('pages.imports.history.searchFilename')}
                            aria-label={t('pages.imports.history.searchFilename')}
                        />
                        {showSourceFilter && (
                            <select
                                value={sourceFilter}
                                onChange={(event) => setFilter('source', event.target.value)}
                                aria-label={t('pages.imports.history.filterSource')}
                            >
                                <option value="">{t('pages.imports.history.allSources')}</option>
                                <option value="csv">{t('pages.imports.format.csv')}</option>
                                <option value="sdatch">{t('pages.imports.format.sdatch')}</option>
                            </select>
                        )}
                    </div>
                </Toolbar>
            </div>
            <div className="table-card">
                <DataTable
                    data={rows}
                    columns={columns}
                    getRowId={getRowId}
                    initialSorting={[{ id: 'created_at', desc: true }]}
                    columnFilters={filters}
                    onColumnFiltersChange={onFiltersChange}
                    emptyMessage={t('pages.imports.noRows')}
                />
            </div>
        </>
    )
}
