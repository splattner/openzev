import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { allowNavigation, useDraftConfirm } from '../../components/useDraftGuard'
import { useMinWidth } from '../../lib/useMinWidth'
import type { SupplementarySource } from '../../types/api'

const SOURCE_PARAM = 'source'

/** Marks the history entry that opening a source added, so X can take it back instead of leaving a Back step. */
const PANE_STATE = { sourcePane: true }

/** The source the URL asks to be open (the page checks that the user may see it). */
export function useSelectedSourceId(): string | null {
    const [searchParams] = useSearchParams()
    return searchParams.get(SOURCE_PARAM)
}

interface Options {
    /** The id from `useSelectedSourceId`. */
    selectedSourceId: string | null
    /** A source is actually shown: the id names one the user may see. */
    paneOpen: boolean
    /** Content width (rem) from which the list and the pane sit side by side; below it the pane takes the area. */
    splitMinRem: number
    confirm: Parameters<typeof useDraftConfirm>[0]['confirm']
}

/**
 * Keep the open source in ?source=<id>. Opening adds a history entry, switching replaces it and
 * closing returns to the list. Preserve scroll and restore focus to the opener. Confirm before
 * discarding a typed key (UI patterns §6.2).
 */
export function useSourcePane({ splitMinRem, confirm, selectedSourceId, paneOpen }: Options) {
    const [, setSearchParams] = useSearchParams()
    const location = useLocation()
    const navigate = useNavigate()
    const [splitRef, fitsTwoPanes] = useMinWidth<HTMLDivElement>(splitMinRem)
    const paneTitleRef = useRef<HTMLHeadingElement>(null)
    const focusRequest = useRef<{ kind: 'pane' } | { kind: 'control'; id: string } | null>(null)
    const listScroll = useRef<number | null>(null)
    const bypassGuard = useRef(false)
    const [paneDirty, setPaneDirty] = useState(false)
    const guard = useDraftConfirm({ dirty: paneDirty, confirm, bypass: bypassGuard })

    /** The pane shows `source`; `open` says whether there is one to show (the caller decides who may see which). */
    function openSource(source: Pick<SupplementarySource, 'id'>) {
        if (source.id === selectedSourceId) return
        const fromList = !selectedSourceId
        guard.run(() => {
            if (fromList) {
                focusRequest.current = { kind: 'pane' }
                if (!fitsTwoPanes) listScroll.current = window.scrollY
            }
            allowNavigation(bypassGuard, () => setSearchParams((previous) => {
                const next = new URLSearchParams(previous)
                next.set(SOURCE_PARAM, source.id)
                return next
            }, { replace: !fromList, state: fromList ? PANE_STATE : location.state }))
        })
    }

    // X takes back the step opening added; a pane reached by a link has no step of ours behind it.
    function closePane() {
        guard.run(() => {
            if (selectedSourceId) focusRequest.current = { kind: 'control', id: selectedSourceId }
            if (location.state?.sourcePane) {
                navigate(-1)
                return
            }
            setSearchParams((previous) => {
                const next = new URLSearchParams(previous)
                next.delete(SOURCE_PARAM)
                return next
            }, { replace: true })
        })
    }

    const listHidden = paneOpen && !fitsTwoPanes

    useEffect(() => {
        const request = focusRequest.current
        if (!request) return
        if (request.kind === 'pane' && paneOpen) {
            // Beside the list the pane is already in view; only one that replaces it needs scrolling to.
            paneTitleRef.current?.focus({ preventScroll: fitsTwoPanes })
        } else if (request.kind === 'control' && !paneOpen) {
            document.querySelector<HTMLElement>(`[data-source-open="${CSS.escape(request.id)}"]`)?.focus()
        } else {
            return
        }
        focusRequest.current = null
    }, [paneOpen, fitsTwoPanes])

    // The list comes back where the user left it.
    useLayoutEffect(() => {
        if (!listHidden && listScroll.current !== null) {
            window.scrollTo(0, listScroll.current)
            listScroll.current = null
        }
    }, [listHidden])

    const draftNavigation = paneDirty ? { ask: guard.ask, isActive: guard.isActive, bypass: bypassGuard } : null
    return { draftNavigation, splitRef, fitsTwoPanes, listHidden, paneTitleRef, setPaneDirty, openSource, closePane }
}
