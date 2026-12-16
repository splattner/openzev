import { faPlus } from '@fortawesome/free-solid-svg-icons'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { useEffect, useId, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { useDraftConfirm, type ConfirmOptions } from '../../components/useDraftGuard'
import type { DynamicTariffSource } from '../../types/api'
import { DynamicSourceForm } from './DynamicSourceFormModal'

export function useSourceEditor(premium: boolean, onSaved: (source: DynamicTariffSource) => void) {
  const { t } = useTranslation()
  const id = useId()
  const opener = useRef<HTMLButtonElement>(null)
  const wasOpen = useRef(false)
  const section = useRef<HTMLElement>(null)
  const [open, setOpen] = useState(false)
  const [dirty, setDirty] = useState(false)
  const [dialog, confirm] = useState<ConfirmOptions | null>(null)
  const bypass = useRef(false)
  const guard = useDraftConfirm({ dirty, confirm, bypass })
  const label = t(premium ? 'pages.tariffs.form.addReference' : 'pages.tariffs.form.createDynamicSource')

  useEffect(() => {
    if (open) section.current?.querySelector<HTMLElement>('input, select')?.focus()
    else if (wasOpen.current) opener.current?.focus()
    wasOpen.current = open
  }, [open])

  function close() {
    confirm(null)
    setOpen(false)
    setDirty(false)
  }

  return {
    open,
    dirty,
    button: (
      <div className="grid-span-full">
        <button ref={opener} className="button button-secondary button-compact" type="button" onClick={() => setOpen(true)}>
          <FontAwesomeIcon icon={faPlus} fixedWidth />
          {label}
        </button>
      </div>
    ),
    section: open && (
      <section ref={section} className="tariff-pane-section" aria-labelledby={id}>
        <h3 id={id}>{label}</h3>
        <DynamicSourceForm premiumReference={premium} onDirtyChange={setDirty} onSaved={onSaved}
          onClose={close} onCancel={() => guard.run(close)} />
        {dialog && <ConfirmDialog {...dialog} onCancel={() => confirm(null)} />}
      </section>
    ),
  }
}
