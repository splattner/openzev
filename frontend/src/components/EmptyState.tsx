import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import type { IconDefinition } from '@fortawesome/free-solid-svg-icons'
import { useId, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'

export type EmptyStateAction = {
    labelKey: string
    variant?: 'primary' | 'secondary'
    icon?: IconDefinition
} & (
    | { to: string; onClick?: never }
    | { onClick: () => void; to?: never }
)

export type EmptyStateProps = {
    titleKey: string
    /** i18next interpolation values for `titleKey`. */
    titleOptions?: Record<string, unknown>
    /** Omit when the title and the actions already say everything. */
    descriptionKey?: string
    /** i18next interpolation values for `descriptionKey`, e.g. a date range known only at render time. */
    descriptionOptions?: Record<string, unknown>
    /** A further line under the description, for text that holds a link. */
    note?: ReactNode
    actions?: EmptyStateAction[]
}

export function EmptyState({ titleKey, titleOptions, descriptionKey, descriptionOptions, note, actions }: EmptyStateProps) {
    const { t } = useTranslation()
    const titleId = useId()
    const descId = useId()

    return (
        <section className="card empty-state" aria-labelledby={titleId} aria-describedby={descriptionKey ? descId : undefined}>
            <h3 id={titleId}>{titleOptions ? t(titleKey, titleOptions) : t(titleKey)}</h3>
            {descriptionKey && (
                <p id={descId} className="muted">{descriptionOptions ? t(descriptionKey, descriptionOptions) : t(descriptionKey)}</p>
            )}
            {note && <p className="muted">{note}</p>}
            {actions?.length ? (
                <div className="actions-row actions-row-wrap">
                    {actions.map((action, index) => (
                        <ActionButton
                            key={`${action.labelKey}:${typeof action.to === 'string' ? action.to : action.variant ?? 'action'}-${index}`}
                            action={action}
                            label={t(action.labelKey)}
                        />
                    ))}
                </div>
            ) : null}
        </section>
    )
}

function ActionButton({ action, label }: { action: EmptyStateAction; label: string }) {
    const variantClass =
        action.variant === 'secondary' ? 'button button-secondary' : 'button button-primary'
    const content = (
        <>
            {action.icon && <FontAwesomeIcon icon={action.icon} fixedWidth aria-hidden="true" />}
            <span>{label}</span>
        </>
    )

    if (typeof action.to === 'string' && action.to.length > 0) {
        return (
            <Link className={variantClass} to={action.to}>
                {content}
            </Link>
        )
    }

    if (typeof action.onClick === 'function') {
        return (
            <button type="button" className={variantClass} onClick={action.onClick}>
                {content}
            </button>
        )
    }

    return null
}
