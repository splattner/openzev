import { useTranslation } from 'react-i18next'

export function SupplyDemandGuidance() {
    const { t } = useTranslation()
    return (
        <section className="supply-guidance grid-span-full">
            <h3>{t('supply.whenToUse')}</h3>
            <p>{t('supply.suitability', { fixed: t('pages.tariffs.billingModes.fixed_share') })}</p>
        </section>
    )
}

export function SupplyDemandExplanation({ showExample = false }: { showExample?: boolean }) {
    const { t } = useTranslation()
    return (
        <section className="supply-calculation grid-span-full">
            <h3>{t('supply.howCalculated')}</h3>
            <p>{t('supply.inputs')}</p>
            <p>{t('supply.rateInputs')}</p>
            {showExample && <p>{t('supply.rule')}</p>}
            <dl>
                <dt>{t('supply.demandWeight')}</dt>
                <dd>{t('supply.weightFormula')}</dd>
                <dt>{t('supply.beforeLimits')}</dt>
                <dd>{t('supply.priceFormula')}</dd>
            </dl>
            {showExample && (
                <div className="supply-calculation-example">
                    <p>{t('supply.example')}</p>
                    <div>{t('supply.weightExample')}</div>
                    <strong>{t('supply.priceExample')}</strong>
                </div>
            )}
            <p className="muted">{t('supply.limits')}</p>
        </section>
    )
}
