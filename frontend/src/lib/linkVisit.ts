import { useCallback, useLayoutEffect, useRef } from 'react'

/** A native fragment navigation can change history before React commits
 * the next visit. LinkEntry remounts its consumers for each new link. */
export function useCurrentLinkVisit() {
  const active = useRef<() => boolean>(() => false)
  useLayoutEffect(() => {
    const key = window.history.state?.key
    active.current = () => window.history.state?.key === key && !window.location.hash
    return () => { active.current = () => false }
  }, [])
  return useCallback(() => active.current(), [])
}

// Responses can set cookies after navigation. Order sign-ins and their
// identity reads in this document, including a return to the login form.
let pending = Promise.resolve()

export function runSessionExchange<T>(exchange: () => Promise<T>): Promise<T> {
  const result = pending.then(exchange)
  pending = result.then(() => undefined, () => undefined)
  return result
}

export function useLinkExchange() {
  const current = useCurrentLinkVisit()
  return useCallback((exchange: (current: () => boolean) => Promise<void>) =>
    runSessionExchange(async () => {
      if (current()) await exchange(current)
    }), [current])
}
