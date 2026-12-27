import { z } from 'zod'

// Keep form validation on Zod's interpreter. The SPA forbids eval and Function.
z.config({ jitless: true })

export { z }
