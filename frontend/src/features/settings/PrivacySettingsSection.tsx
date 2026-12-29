import { useMemo, useRef, useState, type FormEvent } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Notice } from '../../components/Notice'
import { PageState } from '../../components/PageState'
import { useDraftConfirm, useRegisterDraftNavigation, type ConfirmOptions } from '../../components/useDraftGuard'
import { updateAppSettings } from '../../lib/api/auth'
import { apiErrorPayload } from '../../lib/api/errors'
import { queryKeys } from '../../lib/api/queryKeys'
import { useAppSettings } from '../../lib/appSettings'
import { APP_LANGUAGES } from '../../lib/options'
import { useToast } from '../../lib/toast'
import type { PrivacySettings } from '../../types/api'

export function PrivacySettingsSection({ confirm }: { confirm: (options: ConfirmOptions) => void }) {
    const { t, i18n } = useTranslation()
    const { pushToast } = useToast()
    const queryClient = useQueryClient()
    const { settings, isLoading, applySettings } = useAppSettings()
    const [draft, setDraft] = useState<PrivacySettings>({})
    const values = { ...settings, ...draft }
    const languages = useMemo(() => new Intl.DisplayNames(i18n.language, { type: 'language' }), [i18n.language])
    const save = useMutation({
        mutationFn: updateAppSettings,
        onSuccess: (data) => {
            if (!applySettings(data)) return
            void queryClient.invalidateQueries({ queryKey: queryKeys.public.privacyNotice() })
            void queryClient.invalidateQueries({ queryKey: queryKeys.zev.buildingMapTiles() })
            setDraft({})
            pushToast(t('adminSystemSettings.privacy.saved'), 'success')
        },
    })
    const dirty = Object.keys(draft).length > 0
    const bypass = useRef(false)
    const guard = useDraftConfirm({ dirty, saving: save.isPending, confirm, bypass })
    useRegisterDraftNavigation({ ...guard, bypass })

    function edit(field: keyof PrivacySettings, value: string) {
        if (save.isError) save.reset()
        setDraft(previous => {
            const next = { ...previous, [field]: value }
            if (value === settings[field]) delete next[field]
            return next
        })
    }
    function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault()
        if (dirty && !save.isPending) save.mutate(draft)
    }
    const errors = apiErrorPayload(save.error)
    const urlError = !!errors?.map_tile_url
    const creditError = !!errors?.map_tile_attribution
    const hasSettings = settings.map_tile_url !== undefined

    return (
        <PageState
            isLoading={isLoading}
            isError={!isLoading && !hasSettings}
            error={t('adminSystemSettings.privacy.loadError')}
            onRetry={() => void queryClient.invalidateQueries({ queryKey: queryKeys.auth.appSettings() })}
        >
            <form className="page-stack privacy-settings" onSubmit={submit}>
                <section className="card form-section">
                    <div className="settings-intro">
                        <h3>{t('privacyNotice.title')}</h3>
                        <p className="muted m-0">{t('adminSystemSettings.privacy.description')}</p>
                    </div>
                    <fieldset className="form-grid" disabled={save.isPending}>
                        {APP_LANGUAGES.map(lang => {
                            const field = `privacy_notice_${lang}` as const
                            return (
                                <label key={lang}>
                                    <span>{languages.of(lang)}</span>
                                    <textarea
                                        name={field}
                                        lang={lang}
                                        rows={5}
                                        maxLength={4000}
                                        value={values[field] ?? ''}
                                        onChange={event => edit(field, event.target.value)}
                                    />
                                </label>
                            )
                        })}
                    </fieldset>
                    <small className="muted">{t('adminSystemSettings.privacy.fallback')}</small>
                </section>
                <section className="card form-section">
                    <div className="settings-intro">
                        <h3>{t('adminSystemSettings.privacy.tiles')}</h3>
                        <p className="muted m-0">{t('adminSystemSettings.privacy.tileDescription')}</p>
                    </div>
                    <fieldset className="form-grid" disabled={save.isPending}>
                        <label>
                            <span>{t('adminSystemSettings.privacy.url')}</span>
                            <input
                                name="map_tile_url"
                                type="text"
                                inputMode="url"
                                maxLength={2048}
                                spellCheck={false}
                                value={values.map_tile_url ?? ''}
                                required={!!values.map_tile_attribution?.trim()}
                                onChange={event => edit('map_tile_url', event.target.value)}
                                aria-invalid={urlError}
                                aria-describedby="map-url-hint"
                            />
                            <small id="map-url-hint" className={urlError ? 'field-error' : 'muted'} role={urlError ? 'alert' : undefined}>
                                {t(urlError ? 'adminSystemSettings.privacy.invalidUrl' : 'adminSystemSettings.privacy.urlHint')}
                            </small>
                        </label>
                        <label>
                            <span>{t('adminSystemSettings.privacy.attribution')}</span>
                            <input
                                name="map_tile_attribution"
                                maxLength={250}
                                value={values.map_tile_attribution ?? ''}
                                required={!!values.map_tile_url?.trim()}
                                onChange={event => edit('map_tile_attribution', event.target.value)}
                                aria-invalid={creditError}
                                aria-describedby="map-credit-hint"
                            />
                            <small id="map-credit-hint" className={creditError ? 'field-error' : 'muted'} role={creditError ? 'alert' : undefined}>
                                {t(creditError ? 'adminSystemSettings.privacy.missingCredit' : 'adminSystemSettings.privacy.attributionHint')}
                            </small>
                        </label>
                    </fieldset>
                    <button
                        type="button"
                        className="button button-secondary"
                        disabled={save.isPending || (!values.map_tile_url && !values.map_tile_attribution)}
                        onClick={() => {
                            edit('map_tile_url', '')
                            edit('map_tile_attribution', '')
                        }}
                    >
                        {t('adminSystemSettings.privacy.resetTiles')}
                    </button>
                </section>
                {save.isError && !urlError && !creditError && <Notice tone="error">{t('adminSystemSettings.privacy.saveError')}</Notice>}
                <div className="actions-row actions-row-end">
                    <button className="button button-primary" type="submit" disabled={save.isPending || !dirty}>
                        {t('common.save')}
                    </button>
                </div>
            </form>
        </PageState>
    )
}
