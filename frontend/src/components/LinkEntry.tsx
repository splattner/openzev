import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router-dom'

const LinkCredential = createContext('')

export function useLinkCredential() {
  return useContext(LinkCredential)
}

/**
 * Remove credentials before mounting the page, even if its lazy import or
 * exchange fails. Only a non-secret visit identifier goes into history.
 * A refresh, another entry or another tab must present its own link.
 */
export function LinkEntry({ field, children }: { field: 's' | 'token'; children: ReactNode }) {
  const { key: entryKey, pathname, search, hash, state } = useLocation()
  const { token: legacySignIn } = useParams()
  const navigate = useNavigate()
  const [visit, setVisit] = useState<{ key: string; path: string; credential: string }>()
  const incoming = Boolean(search || hash || legacySignIn)

  useEffect(() => {
    if (!incoming) {
      // Back/Forward must not replay a different visit or a completed invitation.
      setVisit(saved => saved?.key === state?.linkVisit && !state?.onboardingComplete ? saved : undefined)
      return
    }
    const path = legacySignIn ? '/signin/' : pathname
    const credential = new URLSearchParams(hash.slice(1)).get(field)
      ?? legacySignIn ?? new URLSearchParams(search).get(field) ?? ''
    // Native hash navigations can all have the router key "default".
    const key = crypto.getRandomValues(new Uint32Array(4)).join('-')
    setVisit({ key, path, credential })
    void navigate(path, { replace: true, state: { linkVisit: key } })
  }, [incoming, entryKey, pathname, search, hash, state, legacySignIn, field, navigate])

  if (incoming) return null
  const credential = visit?.path === pathname && visit.key === state?.linkVisit && !state?.onboardingComplete
    ? visit.credential : ''
  return <LinkCredential.Provider key={state?.linkVisit ?? entryKey} value={credential}>{children}</LinkCredential.Provider>
}
