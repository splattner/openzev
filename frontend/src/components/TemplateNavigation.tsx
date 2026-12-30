import { useEffectEvent, useLayoutEffect, useRef } from 'react'
import { createPortal } from 'react-dom'
import { useTranslation } from 'react-i18next'
import { Notice } from './Notice'
import { selectedTemplate, type AdminTemplatesTab } from '../lib/adminTemplateTabs'
import { ConfirmDialog, useConfirmDialog } from './ConfirmDialog'
import { DraftNavigationBlock } from './DraftNavigationBlock'
import { useDraftConfirm } from './useDraftGuard'

export function TemplateNavigation({ category, active, dirty, saving, resetting, failed, focusEditor }: {
    category: AdminTemplatesTab
    active: string
    dirty: boolean
    saving: boolean
    resetting: boolean
    failed: boolean
    focusEditor: () => void
}) {
    const { t } = useTranslation()
    const bypass = useRef(false)
    const { dialog, confirm, handleConfirm, handleCancel } = useConfirmDialog()
    const guard = useDraftConfirm({
        dirty, saving: saving || resetting, bypass,
        confirm: options => confirm(resetting ? { ...options, message: t('admin.templateResetPending') } : options),
    })

    // A failed write changes the decision. Cancel the blocked navigation and
    // reveal the error before the operator can discard a draft that never saved.
    const returnToDraft = useEffectEvent(() => {
        if (!dialog) return
        handleCancel()
        requestAnimationFrame(focusEditor)
    })
    useLayoutEffect(() => {
        if (failed) returnToDraft()
    }, [failed])

    return (
        <>
            <DraftNavigationBlock ask={guard.ask} bypass={bypass} isActive={({ nextLocation }) => {
                if (!guard.isActive()) return false
                // The sidebar and history can navigate without unmounting this editor.
                const path = nextLocation.pathname
                const sameCategory = path === `/admin/templates/${category}` || (category === 'pdf' && path === '/admin/templates')
                return !sameCategory || selectedTemplate(category, new URLSearchParams(nextLocation.search)) !== active
            }} />
            {/* The mobile drawer can make the entire outlet inert while navigation is blocked. */}
            {dialog && createPortal(
                <ConfirmDialog {...dialog} onConfirm={handleConfirm} onCancel={handleCancel} />,
                document.body,
            )}
        </>
    )
}

/** Keep the outcome available on return, even after the global toast expires. */
export function TemplateWriteFailure({ template, onDismiss }: { template: string; onDismiss: () => void }) {
    const { t } = useTranslation()
    return (
        <Notice tone="error" actions={
            <button type="button" className="button button-secondary button-compact" onClick={onDismiss}>
                {t('common.close')}
            </button>
        }>
            {t('admin.templateWriteFailed', { template })}
        </Notice>
    )
}
