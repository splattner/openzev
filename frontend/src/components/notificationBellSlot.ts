import { createContext, type RefCallback } from 'react'

// Pages can place the desktop bell beside the community name.
export const NotificationBellSlot = createContext<RefCallback<HTMLDivElement> | null>(null)
