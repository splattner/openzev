import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { CivilDateInput } from '../../components/CivilDateInput'
import { YearPicker } from '../../components/YearPicker'
import { issueAnnualStatements, issueFinancialSummaries, issueTariffOverview } from '../../lib/api/inbox'
import { reportYears } from '../../lib/dateRangePresets'
import { useBusinessDate } from '../../lib/useBusinessDate'
import { ElcomComparison } from '../tariffs/ElcomComparison'
import { OverviewNoteField } from '../tariffs/OverviewNoteField'
import { saveOverviewNote } from '../tariffs/overviewNote'
import { AudienceFields, useAudience } from './AudienceFields'
import { NotifyField } from './NotifyField'
import { DeliveryDialog, useDelivery, type DeliveryActionProps } from './DeliveryDialog'
import './inbox.css'

export type ReportKind = 'annual_statement' | 'financial_summary' | 'tariff_overview'
const REPORT_KINDS: readonly ReportKind[] = ['annual_statement', 'financial_summary', 'tariff_overview']

/** The years a report can be issued for: this one and the five before it. */
export function issueYears(today: string, selected?: number): number[] {
  return reportYears(today, 6, selected)
}

/** Issue the year's statements or summaries, or the tariff overview, into participants' inboxes (spec §7.2). */
export function IssueReportsDialog({ onClose, zevId, recipients, savedNote = '' }: DeliveryActionProps & { savedNote?: string }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const today = useBusinessDate()
  const [kind, setKind] = useState<ReportKind>('annual_statement')
  const [initialYear] = useState(() => issueYears(today)[1])
  const [year, setYear] = useState(initialYear)
  const years = issueYears(today, year)
  const [asOf, setAsOf] = useState(today)
  const [note, setNote] = useState(savedNote)
  const { audience, selected, blocked, missing, fields } = useAudience(recipients, kind === 'tariff_overview')
  const [notify, setNotify] = useState(false)

  const delivery = useDelivery(async () => {
    const input = { zev: zevId, participantIds: audience === 'selected' ? selected : undefined, notify }
    if (kind === 'tariff_overview') {
      await saveOverviewNote(queryClient, zevId, note, savedNote)
      return issueTariffOverview({ ...input, asOf })
    }
    return (kind === 'annual_statement' ? issueAnnualStatements : issueFinancialSummaries)({ ...input, year })
  })

  const invalid = blocked || missing
  const dirty = kind !== 'annual_statement' || year !== initialYear || asOf !== today || note !== savedNote || audience === 'selected' || notify
  return (
    <DeliveryDialog
      title={t('inbox.issue.title')}
      onClose={onClose}
      dirty={dirty}
      delivery={delivery}
      onSubmit={delivery.send}
      disabled={invalid}
      submitLabel={t('inbox.issue.submit')}
    >
      <label className="grid-span-full">
        <span>{t('inbox.issue.report')}</span>
        <select value={kind} onChange={(event) => setKind(event.target.value as ReportKind)} disabled={delivery.isPending}>
          {REPORT_KINDS.map((value) => <option key={value} value={value}>{t(`inbox.kind.${value}`)}</option>)}
        </select>
        <small className="muted">{t(`inbox.issue.hint.${kind}`)}</small>
      </label>
      {kind === 'tariff_overview' ? (
        <>
          <label className="grid-span-full">
            <span>{t('inbox.issue.asOf')}</span>
            <CivilDateInput value={asOf} onChange={(iso) => setAsOf(iso ?? today)} clearable={false} disabled={delivery.isPending} />
          </label>
          <ElcomComparison zevId={zevId} previewDate={asOf} />
          <OverviewNoteField value={note} onChange={setNote} disabled={delivery.isPending} />
        </>
      ) : (
        <YearPicker years={years} value={year} onChange={setYear} label={t('inbox.issue.year')} className="grid-span-full" disabled={delivery.isPending} />
      )}
      <AudienceFields
        name="inbox-issue-audience"
        {...fields}
        allLabel={t(`inbox.issue.audienceAll.${kind}`)}
        disabled={delivery.isPending}
      />
      {missing && <p role="status" className="muted grid-span-full m-0">{t('inbox.audience.required')}</p>}
      <NotifyField checked={notify} onChange={setNotify} disabled={delivery.isPending} />
      <p className="muted grid-span-full m-0">{t(kind === 'tariff_overview' ? 'inbox.issue.reissueNoteOverview' : 'inbox.issue.reissueNote')}</p>
    </DeliveryDialog>
  )
}
