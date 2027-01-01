import { createContext, useCallback, useContext, useEffect, useEffectEvent, useLayoutEffect, useRef, type RefObject } from 'react'
import { useBlocker, type BlockerFunction } from 'react-router-dom'
import { useTranslation } from 'react-i18next'

export type ConfirmOptions = {
  title: string
  message: string
  confirmText: string
  cancelText: string
  isDangerous: boolean
  onConfirm: () => void
  onCancel: () => void
}

export type DiscardPrompt = Pick<ConfirmOptions, 'title' | 'message' | 'confirmText' | 'cancelText'>

type DraftGuardParams = {
  /**
   * The open form has unsaved changes. A function is read at the moment of
   * asking, for forms whose state lives in the DOM rather than in React.
   */
  dirty: boolean | (() => boolean)
  /** A save is in flight: leaving does not stop it. */
  saving?: boolean
  discardPrompt?: DiscardPrompt
  confirm: (options: ConfirmOptions) => void
  /** Raised while the page performs a navigation of its own, which must not be asked about. */
  bypass: RefObject<boolean>
}

/** Let `change` navigate without the guard asking; the guard resumes right after. */
export function allowNavigation(bypass: RefObject<boolean>, change: () => void) {
  bypass.current = true
  try {
    change()
  } finally {
    queueMicrotask(() => { bypass.current = false })
  }
}

/**
 * The guard without the router: asks before an action in the pane or dialog
 * (`run`) drops unsaved input, and lets the browser warn on a reload or closed
 * tab (`beforeunload`, its own prompt, no recovery afterwards).
 */
export function useDraftConfirm({ dirty, saving = false, discardPrompt, confirm, bypass }: DraftGuardParams) {
  const { t } = useTranslation()
  const dirtyRef = useRef(dirty)
  const savingRef = useRef(saving)

  useLayoutEffect(() => {
    dirtyRef.current = dirty
    savingRef.current = saving
  }, [dirty, saving])

  function isActive() {
    const current = dirtyRef.current
    return (typeof current === 'function' ? current() : current) || savingRef.current
  }

  function ask(onDiscard: () => void, onStay?: () => void, additionalMessage?: string) {
    const prompt = discardPrompt && !savingRef.current ? discardPrompt : {
      title: t('common.unsavedChanges.title'),
      message: t(savingRef.current ? 'common.unsavedChanges.messageSaving' : 'common.unsavedChanges.message'),
      confirmText: t('common.unsavedChanges.discard'),
      cancelText: t('common.unsavedChanges.keepEditing'),
    }
    confirm({
      ...prompt,
      message: additionalMessage ? `${prompt.message} ${additionalMessage}` : prompt.message,
      isDangerous: true,
      onConfirm: () => allowNavigation(bypass, onDiscard),
      onCancel: () => onStay?.(),
    })
  }

  /** Run `action` now, or once the user has agreed to discard the draft. */
  function run(action: () => void) {
    if (isActive()) ask(action)
    else allowNavigation(bypass, action)
  }

  useEffect(() => {
    const onBeforeUnload = (event: BeforeUnloadEvent) => { if (isActive()) event.preventDefault() }
    window.addEventListener('beforeunload', onBeforeUnload)
    return () => window.removeEventListener('beforeunload', onBeforeUnload)
  }, [])

  return { run, ask, isActive }
}

type NavigationDraft = {
  shouldBlock: BlockerFunction
  ask: ReturnType<typeof useDraftConfirm>['ask']
}

type RouterDraft = {
  ask: NavigationDraft['ask']
  isActive: BlockerFunction
  bypass: RefObject<boolean>
}

export const DraftNavigationContext = createContext<((draft: NavigationDraft) => () => void) | null>(null)

function useDraftBlocker(shouldBlock: BlockerFunction, ask: NavigationDraft['ask']) {
  const blocker = useBlocker(shouldBlock)
  const askCurrent = useEffectEvent(ask)
  useEffect(() => {
    if (blocker.state !== 'blocked') return
    askCurrent(blocker.proceed, blocker.reset)
  }, [blocker])
}

/** A page, its detail pane and any open dialog share one React Router blocker. */
export function useDraftNavigationScope(pageDraft?: NavigationDraft & { additionalMessage?: string }) {
  const page = useRef(pageDraft)
  useLayoutEffect(() => { page.current = pageDraft }, [pageDraft])
  const children = useRef<NavigationDraft[]>([])
  const selected = useRef<{ child: NavigationDraft | null; alsoPage: boolean } | null>(null)
  const active = useRef<{ child: NavigationDraft | null; reset: () => void } | null>(null)

  const register = useCallback((draft: NavigationDraft) => {
    children.current.push(draft)
    return () => {
      children.current = children.current.filter(item => item !== draft)
      // A successful save can unmount the dialog along with its prompt.
      if (active.current?.child === draft) {
        active.current.reset()
        active.current = null
      }
    }
  }, [])

  const shouldBlock = useCallback<BlockerFunction>((navigation) => {
    // A clean or dismissed dialog must not hide the pane's unsaved changes.
    const editor = children.current.findLast(draft => draft.shouldBlock(navigation)) ?? null
    const alsoPage = page.current?.shouldBlock(navigation) ?? false
    selected.current = editor || alsoPage ? { child: editor, alsoPage } : null
    return selected.current !== null
  }, [])

  useDraftBlocker(shouldBlock, (proceed, reset) => {
    const request = selected.current
    if (!request || !reset) return
    if (request.child && !children.current.includes(request.child)) {
      reset()
      return
    }
    const owner = { child: request.child, reset }
    active.current = owner
    function finish(action: () => void) {
      if (active.current !== owner) return
      active.current = null
      action()
    }
    const draft = request.child ?? page.current
    draft?.ask(
      () => finish(proceed),
      () => finish(reset),
      request.child && request.alsoPage ? page.current?.additionalMessage : undefined,
    )
  })
  return register
}

/** The router half: browser Back/Forward and links elsewhere in the app. Needs a data router. */
export function useRouterDraftBlock(draft: RouterDraft) {
  const guard = useRef(draft)
  useLayoutEffect(() => { guard.current = draft }, [draft])
  const shouldBlock = useCallback<BlockerFunction>((navigation) =>
    guard.current.isActive(navigation) && !guard.current.bypass.current, [])
  useDraftBlocker(shouldBlock, draft.ask)
}

export function useRegisterDraftNavigation(draft: RouterDraft) {
  const register = useContext(DraftNavigationContext)
  const guard = useRef(draft)
  useLayoutEffect(() => {
    guard.current = draft
  }, [draft])
  const registeredDraft = useRef<NavigationDraft>({
    shouldBlock: (navigation) => guard.current.isActive(navigation) && !guard.current.bypass.current,
    ask: (proceed, reset, additionalMessage) => guard.current.ask(proceed, reset, additionalMessage),
  })
  useLayoutEffect(() => register?.(registeredDraft.current), [register])
}

/**
 * Asks before unsaved input is dropped (SPEC-2026-10-ui-patterns §6.1, §6.2):
 * by an action in the pane (`run`), by browser Back/Forward or a link elsewhere
 * in the app (the router blocker), and by a reload or closed tab
 * (`beforeunload`). Staying leaves the draft and the selection as they were.
 */
export function useDraftGuard(params: DraftGuardParams) {
  const confirmed = useDraftConfirm(params)
  useRouterDraftBlock({ ask: confirmed.ask, isActive: confirmed.isActive, bypass: params.bypass })
  return { run: confirmed.run }
}
