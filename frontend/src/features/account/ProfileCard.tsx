import { useLayoutEffect, useRef, useState, type ChangeEvent, type FormEvent } from 'react'
import { useMutation, useMutationState } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { useAuth } from '../../lib/auth'
import { FormFieldError } from '../../components/FormFieldError'
import { Notice } from '../../components/Notice'
import { useFormErrors } from '../../components/useFormErrors'
import { useToast } from '../../lib/toast'
import { EmailChangeForm } from './EmailChangeForm'

/** The account's own name, plus its email (changed through `EmailChangeForm`). The username is fixed at creation. */
export function ProfileCard({ onDraft }: { onDraft: (draft: { dirty: boolean; saving: boolean }) => void }) {
    const { t } = useTranslation()
    const { user, saveProfileName, isCurrentSession } = useAuth()
    const { pushToast } = useToast()

    const errors = useFormErrors()
    const formRef = useRef<HTMLFormElement>(null)
    const firstName = errors.field('first_name')
    const lastName = errors.field('last_name')

    // Keep newer edits over any pending save, even if the form was remounted.
    type Names = Parameters<typeof saveProfileName>[0]
    const [edits, setEdits] = useState<Names>({})
    const mutationKey = ['profile-name', user?.id]
    const pending = useMutationState({
        filters: { mutationKey, status: 'pending' },
        select: mutation => mutation.state.variables as Names,
    }).at(-1)
    const form = {
        first_name: edits.first_name ?? pending?.first_name ?? user?.first_name ?? '',
        last_name: edits.last_name ?? pending?.last_name ?? user?.last_name ?? '',
    }
    const changes: Names = {}
    if (edits.first_name !== undefined && edits.first_name !== user?.first_name) changes.first_name = edits.first_name
    if (edits.last_name !== undefined && edits.last_name !== user?.last_name) changes.last_name = edits.last_name
    const dirty = Object.keys(changes).length > 0

    const mutation = useMutation({
        mutationKey,
        scope: { id: `profile-name-${user?.id}` },
        mutationFn: saveProfileName,
        onSuccess: (applied, submitted) => {
            if (!applied || !isCurrentSession()) return
            setEdits(current => {
                const next = { ...current }
                if (next.first_name === submitted.first_name) delete next.first_name
                if (next.last_name === submitted.last_name) delete next.last_name
                return next
            })
            pushToast(t('account.profileUpdatedSuccess'), 'success')
        },
        onError: (error, submitted) => {
            if (!isCurrentSession()) return
            const element = formRef.current
            const message = t('account.profileUpdateFailed')
            // The user may have switched tabs or left and reopened the account page.
            if (!element?.getClientRects().length) pushToast(message, 'error')
            if (!element) return
            const values = new FormData(element)
            const unchanged = Object.entries(submitted).filter(([name, value]) => values.get(name) === value)
            if (unchanged.length) errors.showApiError(error, message, unchanged.map(([name]) => name))
            else errors.showError(message)
        },
    })
    const saving = mutation.isPending || !!pending
    useLayoutEffect(() => { onDraft({ dirty, saving }) }, [dirty, saving, onDraft])

    const handleChange = (event: ChangeEvent<HTMLInputElement>) => {
        const { name, value } = event.target
        if (errors.message) errors.reset()
        else errors.clearField(name)
        setEdits((previous) => ({ ...previous, [name]: value }))
    }

    const handleSubmit = (event: FormEvent) => {
        event.preventDefault()
        if (!dirty || saving) return
        errors.reset()
        mutation.mutate(changes)
    }

    return (
        <div className="card">
            <form ref={formRef} id={errors.formId} onSubmit={handleSubmit}>
                <label>
                    <span>{t('account.username')}</span>
                    <input
                        type="text"
                        value={user?.username || ''}
                        disabled
                        style={{ backgroundColor: 'var(--surface)', cursor: 'not-allowed' }}
                    />
                    <small className="muted">{t('account.usernameReadOnly')}</small>
                </label>

                <label>
                    <span>{t('account.firstName')}</span>
                    <input type="text" name="first_name" value={form.first_name} onChange={handleChange} {...firstName.controlProps} />
                    <FormFieldError {...firstName} />
                </label>

                <label>
                    <span>{t('account.lastName')}</span>
                    <input type="text" name="last_name" value={form.last_name} onChange={handleChange} {...lastName.controlProps} />
                    <FormFieldError {...lastName} />
                </label>

                {errors.message && <Notice tone="error">{errors.message}</Notice>}
                <button type="submit" className="button button-primary" disabled={!dirty || saving} style={{ width: '100%' }}>
                    {saving ? t('common.saving') : t('account.updateProfile')}
                </button>
            </form>

            <hr />
            <EmailChangeForm />
        </div>
    )
}
