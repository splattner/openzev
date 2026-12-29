import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faPaperPlane } from '@fortawesome/free-solid-svg-icons'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { CivilDateInput } from '../../components/CivilDateInput'
import { FormModal } from '../../components/FormModal'
import { FormModalFooter } from '../../components/FormModalFooter'
import { YearPicker } from '../../components/YearPicker'
import { formatApiError } from '../../lib/api/errors'
import { issueAnnualStatements, issueFinancialSummaries, issueTariffOverview, type IssueReportInput } from '../../lib/api/inbox'
import { queryKeys } from '../../lib/api/queryKeys'
import { reportYears } from '../../lib/dateRangePresets'
import { useBusinessDate } from '../../lib/useBusinessDate'
import { OverviewNoteField } from '../tariffs/OverviewNoteField'
import { saveOverviewNote } from '../tariffs/overviewNote'
import type { DeliveryResult, Participant } from '../../types/api'
import { AudienceFields, type Audience } from './AudienceFields'
import { NotifyField } from './NotifyField'
import { DeliveryResultNotice } from './DeliveryResultNotice'
import './inbox.css'

export type ReportKind = 'annual_statement' | 'financial_summary' | 'tariff_overview'
const REPORT_KINDS: readonly ReportKind[] = ['annual_statement', 'financial_summary', 'tariff_overview']

type IssueReportsDialogProps = {
  isOpen: boolean
  onClose: () => void
  zevId: string
  participants: readonly Participant[]
  savedNote: string
}

/** Issue the year's statements or summaries, or the tariff overview, into participants' inboxes (spec §7.2). */
export function IssueReportsDialog({ isOpen, onClose, zevId, participants, savedNote }: IssueReportsDialogProps) {
  const { t } = useTranslation()
  return (
    <FormModal isOpen={isOpen} title={t('inbox.issue.title')} onClose={onClose} size="md">
      {isOpen ? <IssueForm onClose={onClose} zevId={zevId} participants={participants} savedNote={savedNote} /> : null}
    </FormModal>
  )
}

/** The years a report can be issued for: this one and the five before it. */
export function issueYears(today: string, selected?: number): number[] {
  return reportYears(today, 6, selected)
}

function IssueForm({ onClose, zevId, participants, savedNote }: Omit<IssueReportsDialogProps, 'isOpen'>) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const today = useBusinessDate()
  const [kind, setKind] = useState<ReportKind>('annual_statement')
  const [year, setYear] = useState(() => issueYears(today)[1])
  const years = issueYears(today, year)
  const [asOf, setAsOf] = useState(today)
  const [note, setNote] = useState(savedNote)
  const [audience, setAudience] = useState<Audience>('all')
  const [selected, setSelected] = useState<string[]>([])
  const [notify, setNotify] = useState(false)
  const [result, setResult] = useState<DeliveryResult | null>(null)

  const mutation = useMutation({
    mutationFn: async ({ kind, ...input }: IssueReportInput & { kind: ReportKind }) => {
      if (kind === 'tariff_overview') {
        await saveOverviewNote(queryClient, zevId, note, savedNote)
        return issueTariffOverview(input)
      }
      return (kind === 'annual_statement' ? issueAnnualStatements : issueFinancialSummaries)(input)
    },
    onSuccess: (data) => {
      setResult(data)
      void queryClient.invalidateQueries({ queryKey: queryKeys.inbox.all })
    },
  })

  // Omitting participant IDs issues to everyone eligible.
  const invalid = audience === 'selected' && selected.length === 0
  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (invalid || mutation.isPending) return
    mutation.mutate({
      kind, zev: zevId, notify,
      year: kind === 'tariff_overview' ? undefined : year,
      asOf: kind === 'tariff_overview' ? asOf : undefined,
      participantIds: audience === 'selected' ? selected : undefined,
    })
  }

  if (result) {
    return (
      <div className="grid">
        <DeliveryResultNotice result={result} />
        <div className="dialog-actions">
          <button type="button" className="button button-primary" onClick={onClose}>{t('common.close')}</button>
        </div>
      </div>
    )
  }

  return (
    <form className="inline-form grid" onSubmit={submit} noValidate>
      <label className="grid-span-full">
        <span>{t('inbox.issue.report')}</span>
        <select value={kind} onChange={(event) => setKind(event.target.value as ReportKind)} disabled={mutation.isPending}>
          {REPORT_KINDS.map((value) => <option key={value} value={value}>{t(`inbox.kind.${value}`)}</option>)}
        </select>
        <small className="muted">{t(`inbox.issue.hint.${kind}`)}</small>
      </label>
      {kind === 'tariff_overview' ? (
        <>
          <label className="grid-span-full">
            <span>{t('inbox.issue.asOf')}</span>
            <CivilDateInput value={asOf} onChange={(iso) => setAsOf(iso ?? today)} clearable={false} disabled={mutation.isPending} />
          </label>
          <OverviewNoteField value={note} onChange={setNote} disabled={mutation.isPending} />
        </>
      ) : (
        <YearPicker years={years} value={year} onChange={setYear} label={t('inbox.issue.year')} className="grid-span-full" disabled={mutation.isPending} />
      )}
      <AudienceFields
        name="inbox-issue-audience"
        audience={audience}
        onAudienceChange={setAudience}
        participants={participants}
        selected={selected}
        onSelectedChange={setSelected}
        allLabel={t(`inbox.issue.audienceAll.${kind}`)}
        disabled={mutation.isPending}
      />
      {invalid && <p className="muted grid-span-full m-0">{t('inbox.upload.error.audience')}</p>}
      <NotifyField checked={notify} onChange={setNotify} disabled={mutation.isPending} />
      <p className="muted grid-span-full m-0">{t(kind === 'tariff_overview' ? 'inbox.issue.reissueNoteOverview' : 'inbox.issue.reissueNote')}</p>
      {mutation.isError && (
        <p role="alert" className="text-error grid-span-full m-0">{formatApiError(mutation.error, t('common.error'))}</p>
      )}
      <FormModalFooter
        onCancel={onClose}
        isPending={mutation.isPending}
        disabled={invalid}
        submitIcon={<FontAwesomeIcon icon={faPaperPlane} fixedWidth />}
        submitLabel={t('inbox.issue.submit')}
      />
    </form>
  )
}
