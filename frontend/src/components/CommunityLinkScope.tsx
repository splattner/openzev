import { useEffect, useEffectEvent, useState, type ReactElement } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, Navigate, useLocation, useNavigationType } from 'react-router-dom'
import { useAuth } from '../lib/auth'
import { invoiceRangeFromParams } from '../lib/billingPeriod'
import { singleParam } from '../lib/linkParams'
import { useManagedZev } from '../lib/managedZev'
import { useToast } from '../lib/toast'
import { Notice } from './Notice'
import { PageSkeleton } from './PageSkeleton'

/** Resolve scoped links before the saved community's guards or data queries run. */
export function CommunityLinkScope({ children }: { children: ReactElement }) {
    const { pathname, search, state, key } = useLocation()
    const navigation = useNavigationType()
    const { selectedZevId } = useManagedZev()
    if (!['/metering/imports', '/metering/quality', '/billing/invoices'].includes(pathname)) return children

    const params = new URLSearchParams(search)
    const saved = state?.notificationScope
    const restored = saved?.path === pathname + search && typeof saved.zev === 'string'
    if (!params.has('zev') && !(restored && navigation === 'POP')) {
        // A deliberate switch supersedes the scope saved on this history entry.
        if (restored && selectedZevId !== saved.zev) return <Navigate to={pathname + search} replace />
        return children
    }
    const target = params.has('zev') ? singleParam(params, 'zev') : saved.zev
    return <ResolveNotification key={key} target={target} />
}

function ResolveNotification({ target }: { target: string | null }) {
    const { t } = useTranslation()
    const { pathname, search, state } = useLocation()
    const navigation = useNavigationType()
    const { refreshUser } = useAuth()
    const { selectedZevId, setSelectedZevId, managedZevs, refetch } = useManagedZev()
    const { pushToast } = useToast()
    const [attempt, setAttempt] = useState(0)
    const [destination, setDestination] = useState<string | null>(null)
    const [failed, setFailed] = useState(false)

    // The mounted shell may predate a grant, revocation or disabled community.
    const resolve = useEffectEvent(async (isActive: () => boolean) => {
        await Promise.resolve()
        if (!isActive() || !target) return null
        const user = await refreshUser()
        if (!isActive() || !user?.memberships?.some(m => m.zev === target && m.access === 'manager' && !m.zev_disabled)) return null
        const { data, isError } = await refetch()
        if (isError || !data) throw new Error('Community list unavailable')
        const community = data.find(zev => zev.id === target)
        if (!community || community.disabled_at) return null
        const params = new URLSearchParams(search)
        if (pathname === '/metering/imports') {
            const id = singleParam(params, 'import')
            return id ? pathname + '?' + new URLSearchParams({ import: id }) : null
        }
        const period = invoiceRangeFromParams(singleParam(params, 'period_start'), singleParam(params, 'period_end'),
            pathname === '/billing/invoices' ? community.start_date : null)
        return period ? `${pathname}?period_start=${period.from}&period_end=${period.to}` : null
    })
    const reject = useEffectEvent(() => pushToast(t('notifications.unavailable'), 'error'))
    useEffect(() => {
        let active = true
        void resolve(() => active).then(path => {
            if (!active) return
            if (!path) reject()
            setDestination(path ?? '/')
        }).catch(() => { if (active) setFailed(true) })
        return () => { active = false }
    }, [attempt])

    // Wait for the provider to publish the refreshed list before picking a new grant.
    const available = managedZevs.some(zev => zev.id === target)
    useEffect(() => {
        if (destination && destination !== '/' && available && target && selectedZevId !== target) {
            setSelectedZevId(target, { persist: false })
        }
    }, [destination, available, target, selectedZevId, setSelectedZevId])

    if (failed) return (
        <main className="center-screen">
            <Notice tone="error" focusRetryIfLost onRetry={() => { setFailed(false); setAttempt(value => value + 1) }}
                actions={<Link to="/" replace state={{ fromNotification: true }}>{t('nav.overview')}</Link>}>
                {t('notifications.communityError')}
            </Notice>
        </main>
    )
    // Retry is an explicit navigation even when the link was opened by a reload.
    const focus = attempt > 0 || (navigation !== 'POP' && state?.fromNotification === true)
        ? { fromNotification: true } : undefined
    if (destination === '/') return <Navigate to="/" replace state={focus} />
    if (!destination || !available || selectedZevId !== target) return <PageSkeleton variant="page" />
    return <Navigate to={destination} replace state={{
        ...focus, notificationScope: { zev: target, path: destination },
    }} />
}
