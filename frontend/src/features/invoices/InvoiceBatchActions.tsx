import { useId } from 'react'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faDownload, faEllipsis } from '@fortawesome/free-solid-svg-icons'
import { useTranslation } from 'react-i18next'
import { ActionMenu, type ActionMenuItem } from '../../components/ActionMenu'

type InvoiceBatchActionsProps = {
  /** The promoted next batch step, or null when the period holds no work. */
  recommendedAction: ActionMenuItem | null
  menuItems: ActionMenuItem[]
  /** Stored documents in the period; drives the download button. */
  pdfCount: number
  anyBatchPending: boolean
  onDownloadAll: () => void
  workbookDownload?: { onClick: () => void; disabled: boolean; busy: boolean }
  lineDownload?: { onClick: () => void; disabled: boolean }
}

/** Period-wide actions: next step, downloads and overflow. */
export function InvoiceBatchActions({
  recommendedAction,
  menuItems,
  pdfCount,
  anyBatchPending,
  onDownloadAll,
  lineDownload,
  workbookDownload,
}: InvoiceBatchActionsProps) {
  const { t } = useTranslation()
  const scopeId = useId()

  const menuActions = menuItems.filter((item) => item.key !== recommendedAction?.key)
  const hasMenu = menuActions.length > 0 && (anyBatchPending || menuActions.some((item) => !item.disabled))
  if (!recommendedAction && pdfCount === 0 && !lineDownload && !workbookDownload && !hasMenu) return null

  const workbook = workbookDownload && {
    key: 'electricity-costs',
    icon: <FontAwesomeIcon icon={faDownload} fixedWidth />,
    label: workbookDownload.busy ? t('pages.reports.downloading') : t('pages.reports.ancillary.download'),
    disabled: workbookDownload.disabled,
    onClick: workbookDownload.onClick,
  }

  return (
    <div className="invoice-batch-actions" role="group" aria-label={t('pages.invoices.batch.title')}>
      {recommendedAction && (
        <button
          className="button button-primary"
          type="button"
          disabled={recommendedAction.disabled}
          onClick={recommendedAction.onClick}
        >
          {recommendedAction.icon}
          {recommendedAction.label}
        </button>
      )}
      {/* Omitted with nothing to act on; disabled only while a batch runs. */}
      {pdfCount > 0 && (
        <button
          className="button button-secondary"
          type="button"
          disabled={anyBatchPending}
          onClick={onDownloadAll}
        >
          <FontAwesomeIcon icon={faDownload} fixedWidth />
          {t('pages.invoices.batch.downloadAll')} ({pdfCount})
        </button>
      )}
      {lineDownload && (
        <button
          className="button button-secondary"
          type="button"
          aria-describedby={scopeId}
          disabled={lineDownload.disabled}
          onClick={lineDownload.onClick}
        >
          <FontAwesomeIcon icon={faDownload} fixedWidth />
          {t('pages.invoices.batch.downloadLines')}
        </button>
      )}
      {workbook && !hasMenu && (
        <button className="button button-secondary" type="button" disabled={workbook.disabled} onClick={workbook.onClick}>
          {workbook.icon}
          {workbook.label}
        </button>
      )}
      {hasMenu && (
        <ActionMenu
          label={t('pages.invoices.moreBatchActions')}
          iconOnly
          icon={<FontAwesomeIcon icon={faEllipsis} fixedWidth />}
          items={workbook ? [...menuActions, workbook] : menuActions}
        />
      )}
      {lineDownload && (
        <small id={scopeId} className="muted invoice-lines-scope">{t('pages.invoices.batch.linesScope')}</small>
      )}
      {/* The menu closes on click, so its item cannot show that the download is running. */}
      <small role="status" className={hasMenu && workbookDownload?.busy ? 'muted invoice-workbook-status' : 'visually-hidden'}>
        {workbookDownload?.busy ? `${t('pages.reports.ancillary.download')} · ${t('pages.reports.downloading')}` : ''}
      </small>
    </div>
  )
}
