import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Notice } from '../../components/Notice'
import { requestFailureMessage } from '../../lib/api/errors'
import { fetchMeteringAlertEmail, updateMeteringAlertEmail } from '../../lib/api/notifications'
import { queryKeys } from '../../lib/api/queryKeys'
import { useAuth } from '../../lib/auth'

export function MeteringAlertPreference({ userId, zev }: { userId: number; zev: string }) {
    const { t } = useTranslation()
    const { isCurrentSession } = useAuth()
    const client = useQueryClient()
    const queryKey = queryKeys.notifications.meteringEmail(userId, zev)
    const preference = useQuery({ queryKey, queryFn: () => fetchMeteringAlertEmail(zev) })
    const save = useMutation({
        mutationFn: (enabled: boolean) => updateMeteringAlertEmail(zev, { enabled }),
        onMutate: () => client.cancelQueries({ queryKey }),
        onSuccess: data => {
            if (isCurrentSession()) client.setQueryData(queryKey, data)
        },
        onError: () => void client.invalidateQueries({ queryKey }),
    })

    if (preference.isError) {
        return <Notice tone="error" onRetry={() => void preference.refetch()} isRetrying={preference.isFetching}>
            {t('notifications.preferenceError')}
        </Notice>
    }
    return (
        <div aria-busy={preference.isPending || undefined}>
            <label className="checkbox-row">
                <input
                    type="checkbox"
                    checked={preference.data?.enabled ?? false}
                    disabled={preference.isPending || save.isPending}
                    onChange={event => save.mutate(event.target.checked)}
                />
                <span className="checkbox-row-text">
                    <span>{t('notifications.meteringEmail')}</span>
                    {preference.data?.enabled === false && <small className="muted">{t('notifications.meteringHint')}</small>}
                </span>
            </label>
            {save.isError && <Notice tone="error">
                {requestFailureMessage(save.error, t) ?? t('notifications.preferenceError')}
            </Notice>}
        </div>
    )
}
