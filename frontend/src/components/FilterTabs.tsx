import { useTranslation } from 'react-i18next'

export type FilterTab<T> = {
  value: T
  label: string
  count: number
  /** Highlights a nonzero count in red; pages can override its severity. */
  attention?: boolean
  /** Not a narrower or wider cut of the default's list, so an equal count
   * does not mean the same list: shown whenever it has a count. */
  distinct?: boolean
}

type FilterTabsProps<T> = {
  /** Accessible name of the group. */
  label: string
  /** The first option is the default. Press the selected option again to reset. */
  tabs: Array<FilterTab<T>>
  value: T
  onChange: (value: T) => void
}

function filterTabControls<T>(tabs: FilterTab<T>[], value: T) {
  const defaultTab = tabs[0]
  if (!defaultTab) return null
  const shown = tabs.filter((tab, index) => tab.count > 0 && (
    index === 0 || tab.value === value || tab.attention || tab.distinct || tab.count !== defaultTab.count
  ))
  const isFiltered = value !== defaultTab.value
  const needsClear = isFiltered && defaultTab.count === 0 && !shown.some((tab) => tab.value === value)
  if (!needsClear && (shown.length === 0 || (!isFiltered && shown.length === 1 && shown[0] === defaultTab))) return null
  return { defaultTab, shown, needsClear }
}

export function hasFilterTabControls<T>(tabs: FilterTab<T>[], value: T): boolean {
  return filterTabControls(tabs, value) !== null
}

function preserveFilterFocus(button: HTMLButtonElement | null) {
  if (!button) return
  return () => {
    const { ownerDocument } = button
    if (ownerDocument.activeElement !== button) return
    const group = button.parentElement
    const main = button.closest('main[tabindex]')
    queueMicrotask(() => {
      if (button.isConnected || ownerDocument.activeElement !== ownerDocument.body) return
      const fallback = group?.querySelector<HTMLButtonElement>('[data-filter-reset]')
        ?? group?.querySelector('button')
      if (fallback?.isConnected) fallback.focus()
      else if (main instanceof HTMLElement && main.isConnected) main.focus()
    })
  }
}

/** Hide empty tabs and redundant alternatives. Keep an active filter clearable. */
export function FilterTabs<T>({ label, tabs, value, onChange }: FilterTabsProps<T>) {
  const { t } = useTranslation()
  const controls = filterTabControls(tabs, value)
  if (!controls) return null
  const { defaultTab, shown, needsClear } = controls
  return (
    <div className="filter-tabs" role="group" aria-label={label}>
      {shown.map((tab) => {
        const pressed = tab.value === value
        return (
          <button
            key={String(tab.value)}
            type="button"
            ref={preserveFilterFocus}
            className={`filter-tab${tab.attention ? ' filter-tab--attention' : ''}`}
            data-filter-reset={tab === defaultTab ? '' : undefined}
            aria-pressed={pressed}
            onClick={() => onChange(pressed ? defaultTab.value : tab.value)}
          >
            {/* The space keeps the accessible name "Drafts 2"; flex layout drops it visually. */}
            {tab.label}{' '}
            <span className="filter-tab-count">{tab.count}</span>
          </button>
        )
      })}
      {needsClear && (
        <button type="button" className="filter-tab" data-filter-reset="" ref={preserveFilterFocus} onClick={() => onChange(defaultTab.value)}>
          {t('common.clearFilter')}
        </button>
      )}
    </div>
  )
}
