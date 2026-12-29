import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faTrash } from '@fortawesome/free-solid-svg-icons'
import { IconActionButton } from '../../components/IconActionButton'
import { useFieldArray, type UseFormReturn } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { FeasibilityNumberInput } from './FeasibilityNumberInput'
import { emptyParticipantRow, type FeasibilityFormValues } from './useFeasibilityForm'

type Props = {
    form: UseFormReturn<FeasibilityFormValues>
}

export function ParticipantRowsEditor({ form }: Props) {
    const { t } = useTranslation()
    const { fields, append, remove } = useFieldArray({ control: form.control, name: 'participants' })

    return (
        <div className="feasibility-participants">
            {fields.map((field, index) => {
                const named = !!form.getValues(`participants.${index}.name`)?.trim()
                return (
                    <div key={field.id} className="feasibility-participant" role="group"
                        aria-label={t('pages.feasibility.form.participantRow', { number: index + 1 })}>
                        <div className="feasibility-participant-name">
                            <label className="m-0">
                                <span>{t('pages.feasibility.form.participantName')}</span>
                                <input
                                    placeholder={t('pages.feasibility.form.participantNamePlaceholder')}
                                    {...form.register(`participants.${index}.name` as const)}
                                />
                            </label>
                            <IconActionButton
                                danger
                                onClick={() => remove(index)}
                                label={t('pages.feasibility.form.removeParticipant', { number: index + 1 })}
                            >
                                <FontAwesomeIcon icon={faTrash} fixedWidth />
                            </IconActionButton>
                        </div>
                        <div className="feasibility-participant-fields aligned-fields">
                            <label className="m-0">
                                <span>{t('pages.feasibility.form.participantProduction')}</span>
                                <FeasibilityNumberInput form={form} name={`participants.${index}.annual_production_kwh`} required={named} />
                            </label>
                            <label className="m-0">
                                <span>{t('pages.feasibility.form.participantConsumption')}</span>
                                <FeasibilityNumberInput form={form} name={`participants.${index}.annual_consumption_kwh`} required={named} />
                            </label>
                        </div>
                    </div>
                )
            })}
            <button
                type="button"
                className="button button-secondary button-compact"
                onClick={() => append(emptyParticipantRow)}
            >
                {t('pages.feasibility.form.addParticipant')}
            </button>
        </div>
    )
}
