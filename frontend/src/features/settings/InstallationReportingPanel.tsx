import { useState, type FormEvent, type ReactNode } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { ConfirmDialog, useConfirmDialog } from '../../components/ConfirmDialog'
import { CopyButton } from '../../components/CopyButton'
import { Disclosure } from '../../components/Disclosure'
import { Notice, QueryErrorNotice } from '../../components/Notice'
import { PageSkeleton } from '../../components/PageSkeleton'
import {
    approveInstallationReporting,
    deleteInstallationReporting,
    disableInstallationReporting,
    enableInstallationReporting,
    fetchInstallationReportingStatus,
} from '../../lib/api/auth'
import { formatApiError } from '../../lib/api/errors'
import { queryKeys } from '../../lib/api/queryKeys'
import { formatDateTime, useAppSettings } from '../../lib/appSettings'
import type { InstallationReportingBlocker, InstallationReportingStatus } from '../../types/api'

/**
 * Consent, status and withdrawal for voluntary installation reporting
 * (SPEC-2026-12-installation-reporting-pilot §5.8). The server decides every
 * transition. This panel only offers the actions the reported state allows.
 */
export function InstallationReportingPanel() {
    const query = useQuery({
        queryKey: queryKeys.auth.installationReporting(),
        queryFn: ({ signal }) => fetchInstallationReportingStatus(signal),
    })
    const status = query.data
    if (!status) {
        return query.isError
            ? <QueryErrorNotice query={query} messageKey="adminSystemSettings.installationReporting.loadError" />
            : <PageSkeleton variant="lines" />
    }
    return (
        <>
            {query.isError && <QueryErrorNotice query={query} messageKey="adminSystemSettings.installationReporting.loadError" />}
            <ReportingStatus status={status} />
        </>
    )
}

function ReportingStatus({ status }: { status: InstallationReportingStatus }) {
    const { t } = useTranslation()
    const queryClient = useQueryClient()
    const { dialog, confirm, handleConfirm, handleCancel, isLoading: dialogLoading } = useConfirmDialog()
    const onSuccess = (data: InstallationReportingStatus) => {
        queryClient.setQueryData(queryKeys.auth.installationReporting(), data)
    }
    // A refusal usually means the status changed under this page.
    const onError = () => void queryClient.invalidateQueries({ queryKey: queryKeys.auth.installationReporting() })
    const enable = useMutation({ mutationFn: enableInstallationReporting, onSuccess, onError })
    const approve = useMutation({ mutationFn: approveInstallationReporting, onSuccess, onError })
    const disable = useMutation({ mutationFn: disableInstallationReporting, onSuccess, onError })
    const remove = useMutation({ mutationFn: deleteInstallationReporting, onSuccess, onError })

    const mutations = [enable, approve, disable, remove]
    const busy = mutations.some((mutation) => mutation.isPending)
    // The latest attempt speaks: an earlier failure is stale once another action ran.
    const latest = mutations.reduce((a, b) => (b.submittedAt > a.submittedAt ? b : a))

    const { state, stop_reason: stopReason, blockers, disclosure } = status
    const notConfigured = blockers.includes('not_configured')
    const running = state === 'registering' || state === 'active'
    const withdrawn = state === 'stopped' && stopReason === 'withdrawn'
    const mayApprove = blockers.every((blocker) => blocker === 'policy_changed')
        && (withdrawn || (running && blockers.includes('policy_changed')))
    const confirmation = { policy_version: disclosure.policy_version, destination: disclosure.destination }
    const outcome = status.last_outcome && (
        <p className="m-0" role="status">{t(`adminSystemSettings.installationReporting.outcome.${status.last_outcome}`, { contact: disclosure.privacy_contact })}</p>
    )

    function requestDeletion() {
        confirm({
            title: t('adminSystemSettings.installationReporting.deleteTitle'),
            message: t('adminSystemSettings.installationReporting.deleteMessage'),
            confirmText: t('adminSystemSettings.installationReporting.delete'),
            isDangerous: true,
            onConfirm: () => remove.mutateAsync().then(() => undefined, () => undefined),
        })
    }

    let content: ReactNode
    if (state === 'off' && notConfigured) {
        content = <>{outcome}<p className="muted m-0">{t('adminSystemSettings.installationReporting.notAvailable')}</p></>
    } else if (state === 'off') {
        content = (
            <>
                {outcome}
                <Blockers blockers={blockers} />
                {blockers.length === 0 && (
                    <ConsentForm
                        status={status}
                        busy={busy}
                        submitLabel={t('adminSystemSettings.installationReporting.enable')}
                        withInvitation
                        onConfirm={(invitation) => enable.mutate({ ...confirmation, invitation })}
                    />
                )}
            </>
        )
    } else {
        content = (
            <>
                <StatusFacts status={status} />
                <Blockers blockers={blockers} contact={disclosure.privacy_contact} />
                {state === 'stopped' && <p className="m-0">{t(`adminSystemSettings.installationReporting.stopped.${stopReason}`)}</p>}
                {state === 'deleting' && <p className="m-0">{t('adminSystemSettings.installationReporting.deletingHint')}</p>}
                {state === 'delete_failed' && (
                    <Notice tone="warning">{t('adminSystemSettings.installationReporting.deleteFailedHint', { contact: disclosure.privacy_contact })}</Notice>
                )}
                {status.last_sent_report && (
                    <Disclosure summary={t('adminSystemSettings.installationReporting.lastSentReport')}>
                        <pre className="installation-report"><code>{JSON.stringify(status.last_sent_report, null, 2)}</code></pre>
                    </Disclosure>
                )}
                {mayApprove && (
                    <ConsentForm
                        status={status}
                        busy={busy}
                        submitLabel={t(withdrawn ? 'adminSystemSettings.installationReporting.resume' : 'adminSystemSettings.installationReporting.approve')}
                        onConfirm={() => approve.mutate(confirmation)}
                    />
                )}
                {state !== 'deleting' && (
                    <div className="actions-row actions-row-wrap">
                        {running && (
                            <button className="button button-secondary" type="button" disabled={busy} onClick={() => disable.mutate()}>
                                {t('adminSystemSettings.installationReporting.disable')}
                            </button>
                        )}
                        <button
                            className="button button-danger"
                            type="button"
                            disabled={busy}
                            onClick={state === 'delete_failed' ? () => remove.mutate() : requestDeletion}
                        >
                            {t(state === 'delete_failed' ? 'adminSystemSettings.installationReporting.retryDelete' : 'adminSystemSettings.installationReporting.delete')}
                        </button>
                    </div>
                )}
            </>
        )
    }

    return (
        <div className="form-section" aria-busy={busy || undefined}>
            {content}
            {latest.isError && <Notice tone="error">{formatApiError(latest.error, t('adminSystemSettings.installationReporting.actionFailed'))}</Notice>}
            {dialog && <ConfirmDialog {...dialog} isLoading={dialogLoading} onConfirm={handleConfirm} onCancel={handleCancel} />}
        </div>
    )
}

/** Why nothing is being sent. `not_configured` outranks the rest: there is nowhere to send to. */
function Blockers({ blockers, contact = '' }: { blockers: InstallationReportingBlocker[]; contact?: string }) {
    const { t } = useTranslation()
    const shown = blockers.includes('not_configured')
        ? blockers.filter((blocker) => blocker === 'not_configured' || blocker === 'hard_off')
        : blockers
    return shown.map((blocker) => (
        <Notice key={blocker} tone="warning">{t(`adminSystemSettings.installationReporting.blockers.${blocker}`, { contact })}</Notice>
    ))
}

function StatusFacts({ status }: { status: InstallationReportingStatus }) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const when = (value: string | null) => (value ? formatDateTime(value, settings) : null)
    const facts: [string, ReactNode][] = [
        ['status', t(`adminSystemSettings.installationReporting.states.${status.state}`)],
        ['destination', status.consented_destination],
        ['consentedAt', when(status.consented_at)],
        ['lastSuccess', when(status.last_success_at)],
        ['nextAttempt', when(status.next_attempt_at)],
        ['lastError', status.last_error && t(`adminSystemSettings.installationReporting.errors.${status.last_error}`)],
        ['deletionRequested', when(status.deletion_requested_at)],
        ['authorityExpires', when(status.authority_expires_at)],
    ]
    return (
        <dl className="source-facts">
            {facts.filter(([, value]) => value).map(([name, value]) => (
                <FactRow key={name} label={t(`adminSystemSettings.installationReporting.facts.${name}`)}>{value}</FactRow>
            ))}
            {status.installation_id && (
                <>
                    <dt id="installation-reporting-id">{t('adminSystemSettings.installationReporting.facts.installationId')}</dt>
                    <dd>
                        <code>{status.installation_id}</code>{' '}
                        <CopyButton value={status.installation_id} labelId="installation-reporting-id" />
                    </dd>
                </>
            )}
        </dl>
    )
}

function FactRow({ label, children }: { label: string; children: ReactNode }) {
    return <><dt>{label}</dt><dd>{children}</dd></>
}

/** The disclosure, an unchecked box and, for a first opt-in, the invitation. */
function ConsentForm({ status, busy, submitLabel, withInvitation = false, onConfirm }: {
    status: InstallationReportingStatus
    busy: boolean
    submitLabel: string
    withInvitation?: boolean
    onConfirm: (invitation: string) => void
}) {
    const { t } = useTranslation()
    const { disclosure } = status
    const [accepted, setAccepted] = useState(false)
    const [invitation, setInvitation] = useState('')

    function handleSubmit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault()
        if (!accepted) return
        onConfirm(invitation)
    }

    return (
        <form className="form-section" onSubmit={handleSubmit}>
            <dl className="source-facts">
                <FactRow label={t('adminSystemSettings.installationReporting.facts.operator')}>{disclosure.operator_name}</FactRow>
                <FactRow label={t('adminSystemSettings.installationReporting.facts.region')}>{disclosure.hosting_region}</FactRow>
                <FactRow label={t('adminSystemSettings.installationReporting.facts.contact')}>{disclosure.privacy_contact}</FactRow>
                <FactRow label={t('adminSystemSettings.installationReporting.facts.destination')}>{disclosure.destination}</FactRow>
            </dl>
            <ul className="m-0">
                {(['purpose', 'payload', 'identifiable', 'ipAddress', 'retention', 'withdrawal'] as const).map((item) => (
                    <li key={item}>{t(`adminSystemSettings.installationReporting.disclosure.${item}`)}</li>
                ))}
            </ul>
            {withInvitation && (
                <label>
                    <span>{t('adminSystemSettings.installationReporting.invitation')}</span>
                    <input
                        required
                        autoComplete="off"
                        spellCheck={false}
                        pattern="[A-Za-z0-9_\-]{32}"
                        value={invitation}
                        onChange={(event) => setInvitation(event.target.value.trim())}
                    />
                    <small className="muted">{t('adminSystemSettings.installationReporting.invitationHint')}</small>
                </label>
            )}
            <label className="checkbox-row">
                <input type="checkbox" required checked={accepted} onChange={(event) => setAccepted(event.target.checked)} />
                <span>{t('adminSystemSettings.installationReporting.consent')}</span>
            </label>
            <div className="actions-row actions-row-wrap">
                <button className="button button-primary" type="submit" disabled={busy}>{submitLabel}</button>
            </div>
        </form>
    )
}
