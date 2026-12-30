import { createContext, useContext, useId, useRef, useState, type ReactNode, type RefObject } from 'react'
import { ActionTooltip } from './ActionTooltip'
import { useTranslation } from 'react-i18next'
import { DraftNavigationBlock } from './DraftNavigationBlock'
import { Z_MODAL } from '../lib/zLayers'
import { ConfirmDialog } from './ConfirmDialog'
import { useDialogBehavior } from './useDialogBehavior'
import { useDraftConfirm, type ConfirmOptions, type DiscardPrompt } from './useDraftGuard'
import { useUnsavedInput } from './useUnsavedInput'

/** Named widths, chosen for content (SPEC-2026-10-ui-patterns §6.1). Responsive bounds stay in CSS. */
export type FormModalSize = 'xs' | 'sm' | 'md' | 'lg' | 'xl'

interface FormModalProps {
    isOpen: boolean
    title: string
    children: ReactNode
    onClose: () => void
    /** One to three fields: xs. The default sm suits most forms; md/lg for wide forms; xl for wide read-mostly content. */
    size?: FormModalSize
    /**
     * Overrides the unsaved-input check, which reads the form controls. Pass
     * false for a step with nothing to lose (a finished wizard) and true when
     * the draft lives outside the controls.
     */
    dirty?: boolean
    /** Explain what would be lost when the unsaved changes wording doesn't apply. */
    discardPrompt?: DiscardPrompt
    saving?: boolean
    /** For page-owned navigation that saves or preserves this draft; use allowNavigation. */
    navigationBypassRef?: RefObject<boolean>
    returnFocusRef?: RefObject<HTMLElement | null>
}

type FormModalGuard = {
    /** Run `action` (usually leaving the dialog) now, or once the user has agreed to discard the draft. */
    guard: (action: () => void) => void
    saving: boolean
}

const FormModalGuardContext = createContext<FormModalGuard | null>(null)

/**
 * For a Cancel or Close control written by hand inside a `FormModal`: wrap what
 * it does in the returned function so unsaved input is asked about. Outside a
 * dialog the action runs as is. `FormModalFooter` does this for its Cancel.
 */
export function useFormModalGuard() {
    return useContext(FormModalGuardContext)?.guard ?? ((action: () => void) => action())
}

export function useFormModalSaving() {
    return useContext(FormModalGuardContext)?.saving ?? false
}

export function FormModal({ isOpen, ...props }: FormModalProps) {
    return isOpen ? <OpenFormModal {...props} /> : null
}

function OpenFormModal({ title, children, onClose, size = 'sm', dirty, discardPrompt, saving = false, navigationBypassRef, returnFocusRef }: Omit<FormModalProps, 'isOpen'>) {
    const { t } = useTranslation()
    const titleId = useId()
    const [discard, setDiscard] = useState<ConfirmOptions | null>(null)
    const localBypass = useRef(false)
    const bypass = navigationBypassRef ?? localBypass

    // Escape, scrim and X reach the same guard as Cancel.
    const { dialogRef, depth, isTop } = useDialogBehavior({ onClose: requestClose, returnFocusRef })
    const readsDirty = useUnsavedInput(dialogRef)
    const guard = useDraftConfirm({ dirty: dirty ?? readsDirty, discardPrompt, saving, confirm: setDiscard, bypass })
    function guardDismissal(action: () => void) {
        if (!saving) guard.run(action)
    }

    function requestClose() {
        guardDismissal(onClose)
    }

    return (
        <>
            <FormModalGuardContext.Provider value={{ guard: guardDismissal, saving }}>
                <div
                    className="dialog-scrim"
                    style={{ zIndex: Z_MODAL + depth }}
                    onClick={() => { if (isTop()) requestClose() }}
                >
                    <div
                        ref={dialogRef}
                        role="dialog"
                        aria-modal={isTop() || undefined}
                        aria-labelledby={titleId}
                        aria-busy={saving || undefined}
                        tabIndex={-1}
                        className={`form-modal form-modal-${size}`}
                        onClick={(e) => e.stopPropagation()}
                    >
                        <div className="form-modal-header">
                            <h2 id={titleId}>{title}</h2>
                            <ActionTooltip label={t('common.close')} disabled={saving}>
                                <button
                                    type="button"
                                    onClick={requestClose}
                                    disabled={saving}
                                    aria-label={t('common.close')}
                                    className="form-modal-close"
                                >
                                    <span aria-hidden="true">✕</span>
                                </button>
                            </ActionTooltip>
                        </div>
                        {children}
                    </div>
                </div>
            </FormModalGuardContext.Provider>
            {(dirty !== false || saving) && <DraftNavigationBlock ask={guard.ask} isActive={guard.isActive} bypass={bypass} />}
            {discard && (
                <ConfirmDialog
                    {...discard}
                    onConfirm={() => { setDiscard(null); discard.onConfirm() }}
                    onCancel={() => { setDiscard(null); discard.onCancel() }}
                />
            )}
        </>
    )
}
