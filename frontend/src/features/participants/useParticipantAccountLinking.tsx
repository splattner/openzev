import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useLayoutEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { consumeReportedError } from '../../components/ConfirmDialog'
import { linkableAccounts } from '../accounts/accountList'
import { fetchUsers } from '../../lib/api/auth'
import { formatApiError } from '../../lib/api/errors'
import { queryKeys } from '../../lib/api/queryKeys'
import { linkParticipantAccount, unlinkParticipantAccount } from '../../lib/api/zev'
import { useToast } from '../../lib/toast'
import { markListForRefresh } from '../../lib/useManagementList'
import type { Participant } from '../../types/api'
import { LinkAccountModal } from './LinkAccountModal'

type ConfirmOptions = {
    title: string
    message: string
    confirmText: string
    cancelText: string
    isDangerous?: boolean
    onConfirm: () => Promise<void> | void
}

/** Only admins can link or unlink participant accounts, so only they need the account list. */
export function useParticipantAccountLinking({
    isAdmin,
    participants,
    isCurrent,
    confirm,
}: {
    isAdmin: boolean
    participants: Participant[]
    isCurrent: () => boolean
    confirm: (options: ConfirmOptions) => void
}) {
    const { t } = useTranslation()
    const queryClient = useQueryClient()
    const { pushToast } = useToast()
    const [target, setTarget] = useState<{ id: string; name: string; isCurrent: () => boolean } | null>(null)
    const [error, setError] = useState<string | null>(null)
    const available = target && isAdmin && participants.some(row => row.id === target.id && !row.anonymized_at && row.user == null)
    useLayoutEffect(() => {
        if (target && (!available || !target.isCurrent())) setTarget(null)
    }, [target, available, isCurrent])

    const usersQuery = useQuery({ queryKey: queryKeys.auth.users(), queryFn: fetchUsers, enabled: isAdmin })

    function refresh(participant: Participant) {
        markListForRefresh(queryClient, queryKeys.zev.participants(participant.zev))
        void queryClient.invalidateQueries({ queryKey: ['zev', 'participants'] })
        void queryClient.invalidateQueries({ queryKey: queryKeys.auth.users() })
    }

    const linkMutation = useMutation({
        mutationFn: ({ participantId, userId, current }: { participantId: string; userId: number; current: () => boolean }) => {
            if (!current()) throw new Error(t('common.error'))
            return linkParticipantAccount(participantId, userId)
        },
        onSuccess: (participant, { current }) => {
            refresh(participant)
            if (!current()) return
            setTarget(null)
            setError(null)
            pushToast(t('pages.accounts.feedback.linkSuccess'), 'success')
        },
        onError: (err, { current }) => {
            if (current()) setError(formatApiError(err, t('pages.accounts.feedback.linkFailed')))
        },
    })

    const unlinkMutation = useMutation({
        mutationFn: (participantId: string) => unlinkParticipantAccount(participantId),
        onSuccess: (participant) => {
            pushToast(t('pages.accounts.feedback.unlinkSuccess'), 'success')
            refresh(participant)
        },
        onError: (err) => pushToast(formatApiError(err, t('pages.accounts.feedback.unlinkFailed')), 'error'),
    })

    const linkable = linkableAccounts(usersQuery.data ?? [])

    return {
        /** Link needs at least one account to pick from. */
        canLink: isAdmin && linkable.length > 0,
        canUnlink: isAdmin,
        pending: linkMutation.isPending || unlinkMutation.isPending,
        openLink(participant: Participant, name: string) {
            setError(null)
            setTarget({ id: participant.id, name, isCurrent })
        },
        confirmUnlink(participant: Participant, name: string, username: string) {
            confirm({
                title: t('pages.accounts.unlinkTitle'),
                message: t('pages.accounts.unlinkMessage', { username, name }),
                confirmText: t('pages.accounts.unlinkConfirm'),
                cancelText: t('common.cancel'),
                onConfirm: () => consumeReportedError(unlinkMutation.mutateAsync(participant.id)),
            })
        },
        linkModal: target && available ? (
            <LinkAccountModal
                participantName={target.name}
                accounts={linkable}
                error={error}
                pending={linkMutation.isPending}
                onSubmit={(userId) => linkMutation.mutate({ participantId: target.id, userId, current: target.isCurrent })}
                onClose={() => setTarget(null)}
            />
        ) : null,
    }
}
