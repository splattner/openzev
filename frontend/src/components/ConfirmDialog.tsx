import { useCallback, useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { useToast } from '../lib/toast'
import { Z_MODAL } from '../lib/zLayers'
import { useDialogBehavior } from './useDialogBehavior'

interface DialogContent {
    title: string
    message: string
    confirmText?: string
    cancelText?: string
    isDangerous?: boolean
    confirmDisabled?: boolean
    children?: ReactNode
}

// Returning false keeps the dialog open.
type ConfirmationResult = void | false | Promise<void | false>
type ConfirmDialogOptions = DialogContent & { onCancel?: () => void } & (
    | { confirmation?: never; onConfirm: () => ConfirmationResult }
    | { confirmation: { expected: string; label: string }; onConfirm: (value: string) => ConfirmationResult }
)

type ConfirmDialogProps = DialogContent & {
    isLoading?: boolean
    onConfirm: () => void
    onCancel: () => void
}

/** Consume a rejection only when the operation already reports its own error. */
export function consumeReportedError(operation: Promise<unknown>): Promise<void> {
    return operation.then(() => undefined, () => undefined)
}

export function useConfirmDialog() {
    const { t } = useTranslation()
    const { pushToast } = useToast()
    const [state, setState] = useState<{ options: ConfirmDialogOptions; isLoading: boolean; value: string } | null>(null)
    const activeRef = useRef<typeof state>(null)

    useEffect(() => () => { activeRef.current = null }, [])

    const confirm = useCallback((options: ConfirmDialogOptions) => {
        // Each opening owns its completion, even when callers reuse options.
        const next = { options: { ...options }, isLoading: false, value: '' }
        activeRef.current = next
        setState(next)
    }, [])

    const typed = state?.options.confirmation
    const entered = state?.value.trim() ?? ''
    const matches = !typed || (entered.length > 0 && entered === typed.expected.trim())
    const changeValue = (value: string) => {
        if (!state || activeRef.current?.options !== state.options || activeRef.current.isLoading) return
        const next = { ...state, value }
        activeRef.current = next
        setState(next)
    }

    const handleConfirm = async () => {
        if (!state || activeRef.current !== state || state.isLoading || state.options.confirmDisabled || !matches) return
        const pending = { ...state, isLoading: true }
        activeRef.current = pending
        setState(pending)
        try {
            const { options } = state
            const result = options.confirmation ? options.onConfirm(state.value) : options.onConfirm()
            const outcome = result === undefined || result === false ? result : await result
            // Validation refusal keeps the dialog open without reporting an error.
            if (outcome === false && activeRef.current === pending) {
                activeRef.current = state
                setState(state)
            }
        } catch {
            if (activeRef.current === pending) pushToast(t('common.error'), 'error')
        } finally {
            if (activeRef.current === pending) {
                activeRef.current = null
                setState(null)
            }
        }
    }

    const handleCancel = () => {
        if (!state || activeRef.current?.options !== state.options) return
        activeRef.current = null
        setState(null)
        state.options.onCancel?.()
    }

    const dialog = state && typed ? {
        ...state.options,
        confirmDisabled: state.options.confirmDisabled || !matches,
        children: <>
            {state.options.children}
            <label className="grid-span-full">
                <span>{typed.label}</span>
                <input autoComplete="off" required value={state.value} disabled={state.isLoading}
                    onChange={event => changeValue(event.target.value)} />
            </label>
        </>,
    } : state?.options ?? null
    return { dialog, confirm, handleConfirm, handleCancel, isLoading: state?.isLoading ?? false }
}

export function ConfirmDialog({
    title,
    message,
    confirmText,
    cancelText,
    isDangerous = false,
    confirmDisabled = false,
    children,
    isLoading = false,
    onConfirm,
    onCancel,
}: ConfirmDialogProps) {
    const { t } = useTranslation()
    const titleId = useId()
    const { dialogRef, depth, isTop } = useDialogBehavior({ onClose: onCancel })

    return (
        <div
            className="dialog-scrim"
            style={{ zIndex: Z_MODAL + depth }}
            onClick={() => { if (isTop()) onCancel() }}
        >
            <div
                ref={dialogRef}
                role="dialog"
                aria-modal={isTop() || undefined}
                aria-labelledby={titleId}
                tabIndex={-1}
                className="card confirm-dialog"
                onClick={(e) => e.stopPropagation()}
            >
                <h3 id={titleId} className="mb-1">{title}</h3>
                <p className="confirm-dialog-message">{message}</p>
                <p role="status" className={isLoading ? 'confirm-dialog-message' : 'visually-hidden'}>
                    {isLoading ? t('common.actionContinues') : ''}
                </p>
                {children ? <div className="form-grid mb-15">{children}</div> : null}
                <div className="actions-row actions-row-wrap actions-row-end actions-row-gap-lg">
                    <button
                        className="button button-secondary"
                        onClick={onCancel}
                        type="button"
                    >
                        {isLoading ? t('common.close') : (cancelText || t('common.cancel'))}
                    </button>
                    <button
                        className={`button ${isDangerous ? 'button-danger' : 'button-primary'}`}
                        onClick={onConfirm}
                        disabled={isLoading || confirmDisabled}
                        type="button"
                    >
                        {isLoading ? t('common.processing') : (confirmText || t('common.confirm'))}
                    </button>
                </div>
            </div>
        </div>
    )
}
