import { useTranslation } from 'react-i18next'
import { Disclosure } from '../../components/Disclosure'
import { TablePaginationFooter } from '../../components/TablePaginationFooter'
import { BANK_PAGE_SIZE } from '../../lib/api/bankPayments'
import { formatDateTime, useAppSettings } from '../../lib/appSettings'
import type { BankImport } from '../../types/api'

export function ImportHistory({ imports, page, count, loading, onPage }: {
    imports: BankImport[]
    page: number
    count: number
    loading: boolean
    onPage: (page: number) => void
}) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    return (
        <Disclosure summary={t('pages.bankPayments.history.title')} lazy>
            <div className="table-scroll">
                <table className="data-table">
                    <thead>
                        <tr>
                            <th>{t('pages.bankPayments.history.importedAt')}</th>
                            <th>{t('pages.bankPayments.history.file')}</th>
                            <th className="numeric">{t('pages.bankPayments.history.booked')}</th>
                            <th className="numeric">{t('pages.bankPayments.history.review')}</th>
                            <th className="numeric">{t('pages.bankPayments.history.reversed')}</th>
                            <th className="numeric">{t('pages.bankPayments.history.duplicate')}</th>
                            <th className="numeric">{t('pages.bankPayments.history.skipped')}</th>
                            <th>{t('pages.bankPayments.history.by')}</th>
                        </tr>
                    </thead>
                    <tbody>
                        {imports.map((item) => (
                            <tr key={item.id}>
                                <td>{formatDateTime(item.created_at, settings)}</td>
                                <td>{item.file_name}</td>
                                <td className="numeric">{item.booked_count}</td>
                                <td className="numeric">{item.review_count}</td>
                                <td className="numeric">{item.reversed_count}</td>
                                <td className="numeric">{item.duplicate_count}</td>
                                <td className="numeric">{item.skipped_count}</td>
                                <td>{item.created_by_name ?? <span className="muted">-</span>}</td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>
            <TablePaginationFooter pageIndex={page} pageSize={BANK_PAGE_SIZE} rowCount={count}
                loading={loading} onPageChange={onPage} />
        </Disclosure>
    )
}
