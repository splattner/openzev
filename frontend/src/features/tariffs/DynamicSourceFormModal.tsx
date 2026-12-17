import { useEffect, useMemo, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Notice } from '../../components/Notice'
import { FormModal } from '../../components/FormModal'
import {
  createDynamicTariffSource,
  discoverDynamicTariffSource,
  updateDynamicTariffSource,
} from '../../lib/api/tariffs'
import { BFE_RMP_URLS, PREMIUM_TECHNOLOGIES } from './dynamicSources'
import { formatTariffError } from './errors'
import { useAppSettings } from '../../lib/appSettings'
import { queryKeys } from '../../lib/api/queryKeys'
import { useToast } from '../../lib/toast'
import type {
  BfeRmpTechnology,
  DynamicApiVersion,
  DynamicSourceDiscovery,
  DynamicTariffSource,
} from '../../types/api'
import { FormModalCancelButton } from '../../components/FormModalFooter'

type VersionChoice = 'auto' | DynamicApiVersion

type SourceKind = 'vse' | 'bfe_rmp'

const BFE_RMP_TECHNOLOGIES: BfeRmpTechnology[] = [...PREMIUM_TECHNOLOGIES, 'windenergie', 'biomasse']

type FormProps = {
  /** Close after saving or cancelling. */
  onClose: () => void
  onSaved?: (source: DynamicTariffSource) => void
  source?: DynamicTariffSource | null
  onCancel?: () => void
  /** Create only a quarterly reference usable by a statutory premium tariff. */
  premiumReference?: boolean
  /** Whether anything was typed, for the caller's unsaved-input guard. */
  onDirtyChange?: (dirty: boolean) => void
}

type Props = {
  isOpen: boolean
  onClose: () => void
  onSaved?: (source: DynamicTariffSource) => void
  source?: DynamicTariffSource | null
}

function componentKey(component: DynamicSourceDiscovery['components'][number]): string {
  return `${component.tariff_type}\u0000${component.tariff_name}`
}

/**
 * The source form without a shell: in a dialog on the admin page, an inline
 * section beside the tariff form (a pane has no second dialog). Mount it
 * fresh each time it opens.
 */
export function DynamicSourceForm({ onClose, onCancel = onClose, onSaved, source, onDirtyChange, premiumReference = false }: FormProps) {
  const { t } = useTranslation()
  const { settings } = useAppSettings()
  const queryClient = useQueryClient()
  const { pushToast } = useToast()
  const [step, setStep] = useState<1 | 2>(1)
  const [label, setLabel] = useState('')
  const [url, setUrl] = useState('')
  const [versionChoice, setVersionChoice] = useState<VersionChoice>('auto')
  const [discovery, setDiscovery] = useState<DynamicSourceDiscovery | null>(null)
  const [selection, setSelection] = useState('')
  const [tariffName, setTariffName] = useState('')
  const [enabled, setEnabled] = useState(true)
  const [selectedKind, setSourceKind] = useState<SourceKind>('vse')
  const [selectedSeries, setBfeSeries] = useState<'quarterly' | 'monthly'>('quarterly')
  const [selectedTechnology, setBfeTechnology] = useState<BfeRmpTechnology>('pv')

  const sourceKind = premiumReference ? 'bfe_rmp' : selectedKind
  const bfeSeries = premiumReference ? 'quarterly' : selectedSeries
  const technologies: readonly BfeRmpTechnology[] = premiumReference ? PREMIUM_TECHNOLOGIES : BFE_RMP_TECHNOLOGIES
  const bfeTechnology = technologies.includes(selectedTechnology) ? selectedTechnology : 'pv'

  useEffect(() => {
    setStep(1)
    setLabel(source?.label ?? '')
    setUrl(source?.url ?? '')
    setVersionChoice(source?.api_version ?? 'auto')
    setDiscovery(null)
    setSelection('')
    setTariffName(source?.tariff_name ?? '')
    setEnabled(source?.enabled ?? true)
    setSourceKind(source?.api_version === 'bfe_rmp' ? 'bfe_rmp' : 'vse')
    setBfeSeries(
      source?.url === BFE_RMP_URLS.monthly ? 'monthly' : 'quarterly',
    )
    setBfeTechnology((source?.tariff_name as BfeRmpTechnology) || 'pv')
  }, [source])

  const dirty = label !== (source?.label ?? '')
    || url !== (source?.url ?? '')
    || enabled !== (source?.enabled ?? true)
    || (premiumReference && bfeTechnology !== 'pv')
  useEffect(() => { onDirtyChange?.(dirty) }, [dirty, onDirtyChange])

  const discoverMutation = useMutation({
    mutationFn: () => discoverDynamicTariffSource(
      url,
      versionChoice === 'auto' ? undefined : versionChoice,
    ),
    onSuccess: (result) => {
      setDiscovery(result)
      const first = result.components[0]
      setSelection(componentKey(first))
      setTariffName(first.tariff_name)
      setStep(2)
    },
    onError: (error) => pushToast(
      formatTariffError(error, t('pages.dynamicSources.discovery.error'), t, settings),
      'error',
    ),
  })

  const selected = useMemo(
    () => discovery?.components.find((component) => componentKey(component) === selection),
    [discovery, selection],
  )
  const aggregatedTypes = useMemo(
    () => selected?.aggregated_tariff_types ?? [],
    [selected],
  )

  const saveMutation = useMutation({
    mutationFn: (): Promise<DynamicTariffSource & { warnings?: string[] }> => {
      if (source) return updateDynamicTariffSource(source.id, { label, enabled })
      if (sourceKind === 'bfe_rmp') {
        return createDynamicTariffSource({
          label,
          url: BFE_RMP_URLS[bfeSeries],
          api_version: 'bfe_rmp',
          tariff_type: 'feed_in',
          tariff_name: bfeTechnology,
        })
      }
      return createDynamicTariffSource({
        label,
        url,
        api_version: discovery!.api_version,
        tariff_type: selected!.tariff_type,
        tariff_name: selected!.tariff_name || tariffName,
      })
    },
    onSuccess: async (saved) => {
      const queryKey = queryKeys.tariffs.dynamicSources()
      // A failed refresh must still leave the just-created option selectable.
      if (!source) {
        queryClient.setQueryData<DynamicTariffSource[]>(queryKey, current =>
          current && !current.some(item => item.id === saved.id) ? [...current, saved] : current)
      }
      await queryClient.invalidateQueries({ queryKey })
      pushToast(t(source ? 'pages.dynamicSources.updated' : 'pages.dynamicSources.created'), 'success')
      // Units the endpoint publishes but this source cannot bill — surfaced
      // right when the source is configured, not only in the audit trail.
      for (const warning of saved.warnings ?? []) {
        pushToast(warning, 'info')
      }
      onSaved?.(saved)
      onClose()
    },
  })

  function submit(event: React.FormEvent) {
    event.preventDefault()
    if (source) saveMutation.mutate()
    else if (sourceKind === 'bfe_rmp') saveMutation.mutate()
    else if (step === 1) discoverMutation.mutate()
    else if (selected) saveMutation.mutate()
  }

  const pending = discoverMutation.isPending || saveMutation.isPending

  return (
      <form className="form-grid" onSubmit={submit} aria-busy={pending} inert={pending}>
        {saveMutation.isError && (
          <div className="grid-span-full">
            <Notice tone="error">{formatTariffError(saveMutation.error, t('pages.dynamicSources.saveError'), t, settings)}</Notice>
          </div>
        )}
        {!source && sourceKind === 'vse' && (
          <div className="muted grid-span-full">
            {t('pages.dynamicSources.discovery.step', { current: step, total: 2 })}
          </div>
        )}

        {premiumReference ? (
          <p className="muted grid-span-full m-0">{t('pages.tariffs.form.rmpSource')}</p>
        ) : !source && (
          <label className="grid-span-full">
            <span>{t('pages.dynamicSources.form.kind')}</span>
            <select value={sourceKind} onChange={(event) => setSourceKind(event.target.value as SourceKind)}>
              <option value="vse">{t('pages.dynamicSources.form.kindVse')}</option>
              <option value="bfe_rmp">{t('pages.dynamicSources.form.kindBfeRmp')}</option>
            </select>
          </label>
        )}

        <label className="grid-span-full">
          <span>{t('pages.dynamicSources.form.label')}</span>
          <input autoFocus={premiumReference} value={label} onChange={(event) => setLabel(event.target.value)} required />
        </label>

        {!source && sourceKind === 'bfe_rmp' ? (
          <>
            {!premiumReference && (
              <label className="grid-span-full">
                <span>{t('pages.dynamicSources.form.bfeSeries')}</span>
                <select value={bfeSeries} onChange={(event) => setBfeSeries(event.target.value as 'quarterly' | 'monthly')}>
                  <option value="quarterly">{t('pages.dynamicSources.form.bfeSeriesQuarterly')}</option>
                  <option value="monthly">{t('pages.dynamicSources.form.bfeSeriesMonthly')}</option>
                </select>
                <small className="muted">{t('pages.dynamicSources.form.bfeSeriesHint')}</small>
              </label>
            )}
            <label className="grid-span-full">
              <span>{t('pages.dynamicSources.form.bfeTechnology')}</span>
              <select value={bfeTechnology} onChange={(event) => setBfeTechnology(event.target.value as BfeRmpTechnology)}>
                {technologies.map((technology) => (
                  <option key={technology} value={technology}>
                    {t(`pages.dynamicSources.bfeTechnologies.${technology}` as Parameters<typeof t>[0])}
                  </option>
                ))}
              </select>
            </label>
          </>
        ) : source ? (
          <>
            <div className="info-banner grid-span-full">
              <strong>{source.url}</strong>
              <div>
                {t(`pages.dynamicSources.versions.${source.api_version}` as Parameters<typeof t>[0])}
                {' · '}
                {t(`pages.dynamicSources.types.${source.tariff_type}` as Parameters<typeof t>[0])}
                {source.tariff_name ? ` · ${source.tariff_name}` : ''}
              </div>
              <small>{t('pages.dynamicSources.form.identityReplacement')}</small>
            </div>
            <label className="checkbox-label grid-span-full">
              <input
                type="checkbox"
                checked={enabled}
                onChange={(event) => setEnabled(event.target.checked)}
              />
              <span>{t('pages.dynamicSources.form.enabled')}</span>
            </label>
            <small className="muted grid-span-full">
              {t('pages.dynamicSources.form.enabledHint')}
            </small>
          </>
        ) : step === 1 ? (
          <>
            <label className="grid-span-full">
              <span>{t('pages.dynamicSources.form.url')}</span>
              <input type="url" value={url} onChange={(event) => setUrl(event.target.value)} required />
              <small className="muted">{t('pages.dynamicSources.form.urlHint')}</small>
            </label>
            <label className="grid-span-full">
              <span>{t('pages.dynamicSources.form.apiVersion')}</span>
              <select value={versionChoice} onChange={(event) => setVersionChoice(event.target.value as VersionChoice)}>
                <option value="auto">{t('pages.dynamicSources.versions.auto')}</option>
                <option value="v1_0_5">{t('pages.dynamicSources.versions.v1_0_5')}</option>
                <option value="v2_0_0">{t('pages.dynamicSources.versions.v2_0_0')}</option>
              </select>
              <small className="muted">{t('pages.dynamicSources.form.apiVersionHint')}</small>
            </label>
          </>
        ) : (
          <>
            <div className="info-banner grid-span-full">
              {t(
                discovery!.components_discovered
                  ? 'pages.dynamicSources.discovery.detected'
                  : 'pages.dynamicSources.discovery.emptyFallback',
                { version: t(`pages.dynamicSources.versions.${discovery!.api_version}` as Parameters<typeof t>[0]) },
              )}
            </div>
            <label className="grid-span-full">
              <span>{t('pages.dynamicSources.form.tariffType')}</span>
              <select
                value={selection}
                onChange={(event) => {
                  const value = event.target.value
                  setSelection(value)
                  const component = discovery!.components.find((item) => componentKey(item) === value)
                  setTariffName(component?.tariff_name ?? '')
                }}
              >
                {discovery!.components.map((component) => (
                  <option key={componentKey(component)} value={componentKey(component)}>
                    {t(`pages.dynamicSources.types.${component.tariff_type}` as Parameters<typeof t>[0])}
                    {component.tariff_name ? ` — ${component.tariff_name}` : ''}
                  </option>
                ))}
              </select>
            </label>
            {(discovery!.api_version === 'v1_0_5' || !selected?.tariff_name) && (
              <label className="grid-span-full">
                <span>{t('pages.dynamicSources.form.tariffName')}</span>
                <input value={tariffName} onChange={(event) => setTariffName(event.target.value)} required={discovery!.api_version === 'v2_0_0'} />
                <small className="muted">{t(discovery!.api_version === 'v2_0_0'
                  ? 'pages.dynamicSources.form.v2TariffNameHint'
                  : 'pages.dynamicSources.form.v1TariffNameHint')}</small>
              </label>
            )}
            {aggregatedTypes.length > 0 && (
              <div className="warning-banner grid-span-full">
                {t('pages.dynamicSources.form.doubleCountingWarning', {
                  components: aggregatedTypes
                    .map((type) => t(`pages.dynamicSources.types.${type}` as Parameters<typeof t>[0]))
                    .join(', '),
                })}
              </div>
            )}
            <div className="info-banner grid-span-full">
              {t('pages.dynamicSources.form.probeNotice')}
            </div>
          </>
        )}

        <div style={{ gridColumn: '1 / -1', display: 'flex', gap: '1rem', justifyContent: 'flex-end', marginTop: '1rem' }}>
          {!source && sourceKind === 'vse' && step === 2 && (
            <button className="button button-secondary" type="button" onClick={() => setStep(1)} disabled={pending}>
              {t('pages.dynamicSources.discovery.back')}
            </button>
          )}
          <FormModalCancelButton onCancel={onCancel} disabled={pending} />
          <button
            className="button button-primary"
            type="submit"
            disabled={pending || (!source && sourceKind === 'vse' && step === 2 && !selected)}
          >
            {source || sourceKind === 'bfe_rmp'
              ? t(source ? 'common.save' : 'pages.dynamicSources.createAction')
              : step === 1
                ? t('pages.dynamicSources.discovery.continue')
                : t('pages.dynamicSources.createAction')}
          </button>
        </div>
      </form>
  )
}

export function DynamicSourceFormModal({ isOpen, onClose, onSaved, source }: Props) {
  const { t } = useTranslation()
  return (
    <FormModal
      isOpen={isOpen}
      title={t(source ? 'pages.dynamicSources.editTitle' : 'pages.dynamicSources.createTitle')}
      onClose={onClose}
    >
      {isOpen && <DynamicSourceForm onClose={onClose} onSaved={onSaved} source={source} />}
    </FormModal>
  )
}
