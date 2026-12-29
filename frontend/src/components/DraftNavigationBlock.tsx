import { useContext } from 'react'
import { UNSAFE_DataRouterContext } from 'react-router-dom'
import { DraftNavigationContext, useRegisterDraftNavigation, useRouterDraftBlock } from './useDraftGuard'

type Props = Parameters<typeof useRouterDraftBlock>[0]

function RouterDraftBlock(props: Props) {
    useRouterDraftBlock(props)
    return null
}

function ScopedDraftBlock(props: Props) {
    useRegisterDraftNavigation(props)
    return null
}

// React Router supports one blocker, so a pane or dialog shares its host's guard when present.
export function DraftNavigationBlock(props: Props) {
    const router = useContext(UNSAFE_DataRouterContext)
    const scope = useContext(DraftNavigationContext)
    if (!router) return null
    return scope ? <ScopedDraftBlock {...props} /> : <RouterDraftBlock {...props} />
}
