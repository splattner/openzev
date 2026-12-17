import { createContext, type RefCallback } from 'react'

// A page with a scope line can offer an in-flow home for the shell's desktop bell.
export const NotificationBellSlot = createContext<RefCallback<HTMLDivElement> | null>(null)
