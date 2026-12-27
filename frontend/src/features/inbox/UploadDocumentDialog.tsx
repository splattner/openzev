import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { uploadInboxDocument } from '../../lib/api/inbox'
import { formatBytes } from '../../lib/numbers'
import { AudienceFields, useAudience } from './AudienceFields'
import { DeliveryDialog, useDelivery, type DeliveryActionProps } from './DeliveryDialog'
import { NotifyField } from './NotifyField'
import { MAX_UPLOAD_BYTES, uploadFileProblem } from './documentPresentation'
import './inbox.css'

/** Deliver one PDF to the whole community or to chosen participants (spec §7.2). */
export function UploadDocumentDialog({ onClose, zevId, recipients }: DeliveryActionProps) {
  const { t } = useTranslation()
  const [title, setTitle] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const { audience, selected, blocked, missing, fields } = useAudience(recipients, true)
  const [notify, setNotify] = useState(false)
  // Errors show after the first submit, by the field, instead of a button that is dead for no stated reason.
  const [submitted, setSubmitted] = useState(false)

  const delivery = useDelivery(() =>
    uploadInboxDocument({ zev: zevId, title: title.trim(), file: file as File, audience, participantIds: selected, notify }),
  )

  const problem = file ? uploadFileProblem(file) : null
  const titleMissing = !title.trim()
  const fileMissing = !file
  const invalid = titleMissing || fileMissing || problem !== null || missing || blocked

  const submit = () => {
    setSubmitted(true)
    if (!invalid) delivery.send()
  }

  const dirty = title !== '' || file !== null || audience === 'selected' || notify
  return (
    <DeliveryDialog
      title={t('inbox.upload.title')}
      onClose={onClose}
      dirty={dirty}
      delivery={delivery}
      onSubmit={submit}
      disabled={blocked}
      submitLabel={t('inbox.upload.submit')}
    >
      <label className="grid-span-full">
        <span>{t('inbox.upload.titleField')}</span>
        <input
          type="text"
          maxLength={200}
          value={title}
          onChange={(event) => setTitle(event.target.value)}
          aria-invalid={submitted && titleMissing ? true : undefined}
          disabled={delivery.isPending}
          required
        />
        {submitted && titleMissing && <small className="text-error">{t('inbox.upload.error.title')}</small>}
      </label>
      <label className="grid-span-full">
        <span>{t('inbox.upload.file')}</span>
        <input
          type="file"
          accept="application/pdf,.pdf"
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          aria-invalid={problem || (submitted && fileMissing) ? true : undefined}
          disabled={delivery.isPending}
          required
        />
        <small className={problem || (submitted && fileMissing) ? 'text-error' : 'muted'}>
          {problem
            ? t(`inbox.upload.problem.${problem}`, { limit: formatBytes(MAX_UPLOAD_BYTES) })
            : submitted && fileMissing
              ? t('inbox.upload.error.file')
              : t('inbox.upload.fileHint', { limit: formatBytes(MAX_UPLOAD_BYTES) })}
        </small>
      </label>
      <AudienceFields
        name="inbox-upload-audience"
        {...fields}
        allLabel={t('inbox.upload.audienceAll')}
        disabled={delivery.isPending}
      />
      {submitted && missing && <p role="alert" className="text-error grid-span-full m-0">{t('inbox.audience.required')}</p>}
      <NotifyField checked={notify} onChange={setNotify} disabled={delivery.isPending} />
    </DeliveryDialog>
  )
}
