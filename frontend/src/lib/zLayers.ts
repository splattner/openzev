/**
 * Mantine renders dropdowns in document.body, outside the FormModal that opened them. Keep
 * Z_POPOVER above Z_MODAL in mantineTheme.ts and the toast stack above both.
 */
export const Z_MODAL = 1000

export const Z_POPOVER = 1100

export const Z_TOAST = 1200
