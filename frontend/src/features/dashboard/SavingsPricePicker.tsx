import { faChevronDown } from '@fortawesome/free-solid-svg-icons'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { Combobox, InputBase, useCombobox } from '@mantine/core'
import { useTranslation } from 'react-i18next'
import { formatNumber } from '../../lib/numbers'
import type { SavingsReference } from '../../types/api'
import { savingsUnitPrice } from './dashboardShared'

export function SavingsPricePicker({ references, selected, onChange }: {
    references: SavingsReference[]
    selected?: SavingsReference
    onChange: (source: string) => void
}) {
    const { t } = useTranslation()
    const store = useCombobox({
        onDropdownOpen: () => store.updateSelectedOptionIndex('active', { scrollIntoView: true }),
        onDropdownClose: () => store.resetSelectedOption(),
    })
    function label(row?: SavingsReference) {
        if (!row) return t('savings.manual')
        return (
            <span className="savings-price">
                <span>
                    {t(`savings.profiles.${row.source}`)}
                    <small>{t('savings.profile', { code: row.source, kwh: formatNumber(row.annual_kwh) })}</small>
                </span>
                <span>
                    {row.prices.map(({ year, chf_per_kwh }) => (
                        <span key={year}>{year} · <strong>{savingsUnitPrice(chf_per_kwh)}</strong></span>
                    ))}
                </span>
            </span>
        )
    }
    return (
        <Combobox store={store} onOptionSubmit={value => {
            if (value !== (selected?.source ?? '')) onChange(value)
            store.closeDropdown()
        }}>
            <Combobox.Target targetType="button" withExpandedAttribute>
                <InputBase component="button" type="button" name="reference" value={selected?.source ?? ''}
                    label={t('savings.source')} description={t('savings.sourceHint')} multiline={!!selected} pointer
                    rightSection={<FontAwesomeIcon icon={faChevronDown} size="xs" />} rightSectionPointerEvents="none"
                    onClick={() => store.toggleDropdown()} onBlur={() => store.closeDropdown()}>
                    {label(selected)}
                </InputBase>
            </Combobox.Target>
            <Combobox.Dropdown>
                <Combobox.Options className="savings-prices" aria-label={t('savings.source')}>
                    <Combobox.Option value="" active={!selected} aria-selected={!selected}>{label()}</Combobox.Option>
                    {references.map(row => (
                        <Combobox.Option key={row.source} value={row.source} active={row === selected} aria-selected={row === selected}>
                            {label(row)}
                        </Combobox.Option>
                    ))}
                </Combobox.Options>
            </Combobox.Dropdown>
        </Combobox>
    )
}
