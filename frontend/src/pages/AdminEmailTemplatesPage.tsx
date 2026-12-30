import { useQuery } from '@tanstack/react-query'
import { useEffect, useId, useRef } from 'react'
import { PageSkeleton } from '../components/PageSkeleton'
import { Notice } from '../components/Notice'
import { useTranslation } from 'react-i18next'
import {
    fetchEmailTemplate,
    resetEmailTemplate,
    updateEmailTemplate,
} from '../lib/api/invoices'
import { queryKeys } from '../lib/api/queryKeys'
import { FieldReference, useTemplateTokenInsertion } from '../components/FieldReference'
import { EMAIL_SUBJECT_LIMIT, EMAIL_TEMPLATE_LABEL_KEYS, emailSubjectLength, type EmailTemplateKey } from '../lib/emailTemplateFields'
import { ConfirmDialog, useConfirmDialog } from '../components/ConfirmDialog'
import { TemplateNavigation, TemplateWriteFailure } from '../components/TemplateNavigation'
import { TemplateSourceStatus } from '../components/TemplateSourceStatus'
import { useTemplateDraft, useTemplateWrites } from '../lib/useTemplateDraft'
import type { EmailTemplateResponse } from '../types/api'

/** Templates shipped in the ZEV's invoice language until an operator overrides them. */
const TRANSLATED_TEMPLATE_KEYS = new Set<EmailTemplateKey>(['participant_magic_link', 'zev_access_invitation', 'zev_access_granted', 'document_delivered'])

type EmailDraft = Pick<EmailTemplateResponse, 'subject' | 'body'>
const selectEmailDraft = ({ subject, body }: EmailDraft): EmailDraft => ({ subject, body })
const equalEmailDraft = (left: EmailDraft, right: EmailDraft) => left.subject === right.subject && left.body === right.body

export function AdminEmailTemplatesPage({ template: templateKey }: { template: EmailTemplateKey }) {
    const { t } = useTranslation()
    const templateLabel = t(EMAIL_TEMPLATE_LABEL_KEYS[templateKey])
    const subjectLabelId = useId()
    const subjectRef = useRef<HTMLInputElement>(null)
    const subjectErrorId = useId()
    const bodyRef = useRef<HTMLTextAreaElement>(null)
    const lastFocusedRef = useRef<HTMLInputElement | HTMLTextAreaElement | null>(null)
    const { dialog, confirm, handleConfirm, handleCancel, isLoading: dialogLoading } = useConfirmDialog()

    const queryKey = queryKeys.admin.emailTemplate(templateKey)
    const query = useQuery({
        queryKey,
        queryFn: () => fetchEmailTemplate(templateKey),
    })

    const writes = useTemplateWrites(
        queryKey,
        templateLabel,
        ({ subject, body }: EmailDraft) => updateEmailTemplate(templateKey, subject, body),
        () => resetEmailTemplate(templateKey),
    )
    const busy = writes.busy || dialogLoading
    const { draft, setDraft, changed, accept } = useTemplateDraft(query.data, busy, selectEmailDraft, equalEmailDraft)
    const subject = draft?.subject ?? ''
    const body = draft?.body ?? ''
    const canSave = changed && !busy
    const subjectLength = emailSubjectLength(subject)
    const subjectError = subjectLength > EMAIL_SUBJECT_LIMIT
        ? t('pages.zevSettings.validation.emailSubjectTooLong', { value: EMAIL_SUBJECT_LIMIT })
        : writes.error?.subject ? writes.error.message : null
    useEffect(() => {
        if (writes.error?.subject && !busy) subjectRef.current?.focus()
    }, [writes.error, busy])

    const setSubject = (value: string) => {
        if (writes.error?.subject) writes.clearError()
        setDraft((previous) => previous && { ...previous, subject: value })
    }
    const setBody = (value: string) => setDraft((previous) => previous && { ...previous, body: value })

    const handleInsert = useTemplateTokenInsertion(
        subjectRef,
        bodyRef,
        lastFocusedRef,
        setSubject,
        setBody,
    )

    function save() {
        if (!canSave) return
        if (subjectLength > EMAIL_SUBJECT_LIMIT) {
            subjectRef.current?.focus()
            return
        }
        writes.save({ subject, body }, result => accept(selectEmailDraft(result)))
    }

    function askReset() {
        if (busy || !query.data?.is_customized) return
        confirm({
            title: t('admin.resetBuiltInConfirmTitle', { template: templateLabel }),
            message: t('admin.resetBuiltInConfirmMessage'),
            confirmText: t('admin.resetBuiltIn'),
            onConfirm: () => writes.reset(result => accept(selectEmailDraft(result))),
        })
    }

    const customized = query.data?.is_customized
    const invoice = templateKey === 'invoice_email'
    const description = customized
        ? t(invoice ? 'admin.customInvoiceEmailScope' : 'admin.customTemplateScope')
        : t(invoice ? 'admin.platformInvoiceEmailScope' : 'admin.platformTemplateScope')

    return (
        <>
        <TemplateNavigation category="email" active={templateKey} dirty={changed} saving={writes.saving} resetting={writes.resetting}
            failed={!!writes.error || !!writes.failedAway} focusEditor={() => subjectRef.current?.focus()} />
        {writes.failedAway && <TemplateWriteFailure template={templateLabel} onDismiss={writes.clearError} />}
        <div className="content-with-aside">
            <section className="card page-stack" aria-busy={busy}>
                {query.data && !customized && templateKey === 'team_invitation' && <p className="muted">{t('teams.templateHint')}</p>}
                {query.data && !customized && TRANSLATED_TEMPLATE_KEYS.has(templateKey) && (
                    <p className="muted">{t('admin.emailTemplates.magicLinkLanguageNote')}</p>
                )}
                {query.isLoading && <PageSkeleton variant="card" />}
                {query.isError && !query.data && (
                    <Notice tone="error" onRetry={() => void query.refetch()} isRetrying={query.isFetching}>
                        {t('admin.templateLoadError')}
                    </Notice>
                )}
                {query.isError && query.data && (
                    <Notice tone="warning" onRetry={() => void query.refetch()} isRetrying={query.isFetching}>
                        {t('common.refreshError')}
                    </Notice>
                )}
                {query.data && (
                    <>
                        <TemplateSourceStatus
                            source={query.data.is_customized ? 'customized' : 'builtIn'}
                            changed={changed}
                            description={description}
                        />
                        {writes.error && !writes.error.subject && <Notice tone="error">{writes.error.message}</Notice>}
                        <label>
                            <span>
                                <span id={subjectLabelId}>{t('admin.emailTemplates.subject')}</span>{' '}
                                <span className="muted">{subjectLength} / {EMAIL_SUBJECT_LIMIT}</span>
                            </span>
                            <input
                                ref={subjectRef}
                                aria-labelledby={subjectLabelId}
                                onFocus={() => { lastFocusedRef.current = subjectRef.current }}
                                type="text"
                                value={subject}
                                disabled={busy}
                                aria-invalid={subjectError ? true : undefined}
                                aria-describedby={subjectError ? subjectErrorId : undefined}
                                onChange={(e) => setSubject(e.target.value)}
                            />
                            {subjectError && <small className="field-error" id={subjectErrorId} role="alert">{subjectError}</small>}
                        </label>
                        <label>
                            <span>{t('admin.emailTemplates.body')}</span>
                            <textarea
                                ref={bodyRef}
                                onFocus={() => { lastFocusedRef.current = bodyRef.current }}
                                className="mono-editor"
                                rows={24}
                                value={body}
                                disabled={busy}
                                onChange={(e) => setBody(e.target.value)}
                            />
                        </label>
                        <div className="actions-row actions-row-wrap">
                            <button
                                className="button button-primary"
                                type="button"
                                disabled={!canSave}
                                onClick={save}
                            >
                                {writes.saving ? t('common.saving') : t('common.save')}
                            </button>
                            {query.data.is_customized && (
                                <button
                                    className="button button-secondary"
                                    type="button"
                                    disabled={busy}
                                    onClick={askReset}
                                >
                                    {writes.resetting ? t('admin.templateResetting') : t('admin.resetBuiltIn')}
                                </button>
                            )}
                        </div>
                    </>
                )}
            </section>
            {query.data ? (
                <FieldReference
                    groups={query.data.fields ?? []}
                    content={`${subject}\n${body}`}
                    onInsert={busy ? undefined : handleInsert}
                />
            ) : query.isLoading ? (
                <PageSkeleton variant="card" />
            ) : null}
        </div>
        {dialog && <ConfirmDialog {...dialog} isLoading={dialogLoading} onConfirm={handleConfirm} onCancel={handleCancel} />}
        </>
    )
}
