import { useCallback, useLayoutEffect, useRef } from 'react'

/** Each LinkEntry visit mounts fresh consumers. A native fragment navigation
 * can change history before React commits the next visit. */
export function useCurrentLinkVisit() {
  const active = useRef<() => boolean>(() => false)
  useLayoutEffect(() => {
    const key = window.history.state?.key
    active.current = () => window.history.state?.key === key && !window.location.hash
    return () => { active.current = () => false }
  }, [])
  return useCallback(() => active.current(), [])
}

// A response can set session cookies even after the page unmounts. Keep
// exchanges in this document in order, and skip abandoned visits in the queue.
let pending = Promise.resolve()

export function useLinkExchange() {
  const isCurrent = useCurrentLinkVisit()
  return useCallback((exchange: (current: () => boolean) => Promise<void>) => {
    const result = pending.then(() => {
      if (isCurrent()) return exchange(isCurrent)
    })
    pending = result.catch(() => undefined)
    return result
  }, [isCurrent])
}
