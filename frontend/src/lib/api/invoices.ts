import { isAxiosError } from 'axios'
import { todayBusinessIso } from '../dates'
import { filenameFromDisposition } from '../downloadBlob'
import type {
  AncillaryCostsParams,
  AnnualReport,
  BatchApprovalResult,
  CorrectInvoiceResponse,
  Credit,
  CreditKind,
  CreditStatus,
  DashboardStats,
  EmailTemplateResponse,
  EmailTemplateMutationResponse,
  Invoice,
  InvoiceCalculation,
  LocalPriceRow,
  InvoiceListFilters,
  InvoicePeriodOverview,
  PaginatedResponse,
  PdfTemplateResponse,
  PdfTemplateMutationResponse,
  SendAllResult,
} from '../../types/api'
import { api } from './client'
import { fetchAllPages } from './pagination'

export async function fetchInvoices(
  zevId?: string,
  options?: InvoiceListFilters,
): Promise<Invoice[]> {
  // Without zev_id the API returns invoices across all visible communities (#411).
  const path = '/invoices/invoices/'
  const params = { ...options, ...(zevId ? { zev_id: zevId } : {}) }
  if (params.invoice_id === undefined) return fetchAllPages<Invoice>(path, params)
  if (!params.invoice_id) return []
  try {
    const { data } = await api.get<PaginatedResponse<Invoice>>(path, { params })
    return data.results.filter(row => row.id === params.invoice_id)
  } catch (error) {
    if (isAxiosError(error) && error.response?.status === 400 && error.response.data?.invoice_id) return []
    throw error
  }
}

export async function fetchInvoice(invoiceId: string): Promise<Invoice> {
  const { data } = await api.get<Invoice>(`/invoices/invoices/${invoiceId}/`)
  return data
}

export async function generateInvoice(payload: {
  participant_id: string
  period_start: string
  period_end: string
}): Promise<Invoice> {
  const { data } = await api.post<Invoice>('/invoices/invoices/generate/', payload)
  return data
}

export async function generateInvoicesForZev(payload: {
  zev_id: string
  period_start: string
  period_end: string
}): Promise<{ detail: string; queued: boolean; participant_count: number }> {
  const { data } = await api.post<{ detail: string; queued: boolean; participant_count: number }>(
    '/invoices/invoices/generate-all/',
    payload,
  )
  return data
}

export async function approveAllInvoices(payload: {
  zev_id: string
  period_start: string
  period_end: string
}): Promise<BatchApprovalResult> {
  const { data } = await api.post<BatchApprovalResult>('/invoices/invoices/approve-all/', payload)
  return data
}

export async function sendAllInvoices(payload: {
  zev_id: string
  period_start: string
  period_end: string
}): Promise<SendAllResult> {
  const { data } = await api.post<SendAllResult>('/invoices/invoices/send-all/', payload)
  return data
}

export async function generateAllPdfs(payload: {
  zev_id: string
  period_start: string
  period_end: string
}): Promise<{ detail: string; queued: boolean; invoice_count: number }> {
  const { data } = await api.post<{ detail: string; queued: boolean; invoice_count: number }>(
    '/invoices/invoices/generate-pdfs-all/',
    payload,
  )
  return data
}

export async function downloadAllPdfs(payload: {
  zev_id: string
  period_start: string
  period_end: string
}): Promise<Blob> {
  const { data } = await api.post('/invoices/invoices/download-pdfs/', payload, { responseType: 'blob' })
  return data as Blob
}

/** Fetch one annual-statement PDF blob; the caller decides whether to preview or save it. */
export async function downloadAnnualStatement(params: {
  year: number
  participant_id?: string
  zev_id?: string
}, signal?: AbortSignal): Promise<Blob> {
  const { data } = await api.get('/invoices/invoices/annual-statement/', {
    params,
    responseType: 'blob',
    signal,
  })
  return data as Blob
}

export async function fetchAnnualReport(params: { zev_id: string; year: number }): Promise<AnnualReport> {
  const { data } = await api.get<AnnualReport>('/invoices/invoices/annual-report/', { params })
  return data
}

export async function downloadAncillaryCosts(params: AncillaryCostsParams, signal: AbortSignal): Promise<Blob> {
  const { data } = await api.get<Blob>('/invoices/invoices/ancillary-costs/', { params, responseType: 'blob', signal })
  return data
}

export async function downloadFinancialSummary(params: {
  year: number
  zev_id?: string
  participant_id?: string
}, signal?: AbortSignal): Promise<Blob> {
  const { data } = await api.get('/invoices/invoices/financial-summary/', {
    params,
    responseType: 'blob',
    signal,
  })
  return data as Blob
}

export async function downloadTariffOverview(params: {
  zev_id: string
  scope?: 'valid' | 'all'
  as_of?: string
}): Promise<{ blob: Blob; filename: string }> {
  const asOf = params.as_of ?? todayBusinessIso()
  const { data, headers } = await api.get<Blob>('/invoices/invoices/tariff-overview/', {
    params,
    responseType: 'blob',
  })
  return {
    blob: data,
    filename: filenameFromDisposition(headers['content-disposition']) ?? `tariff-overview-${asOf}.pdf`,
  }
}

export async function fetchInvoicePeriodOverview(params: {
  zev_id: string
  period_start: string
  period_end: string
}): Promise<InvoicePeriodOverview> {
  const { data } = await api.get<InvoicePeriodOverview>('/invoices/invoices/period-overview/', { params })
  return data
}

export async function generateInvoicePdf(invoiceId: string): Promise<{ pdf_url: string }> {
  const { data } = await api.post<{ pdf_url: string }>(`/invoices/invoices/${invoiceId}/generate-pdf/`)
  return data
}

/**
 * Revoke the printed invoice link. The token has no expiry, so revocation protects a lost or
 * misdirected copy. A subsequent render can issue a new link.
 */
export async function revokeInvoiceAccessLink(invoiceId: string): Promise<Invoice> {
  const { data } = await api.post<Invoice>(`/invoices/invoices/${invoiceId}/revoke-access/`)
  return data
}

/** Fetch the authenticated PDF blob via the API (not /media/). */
export async function fetchInvoicePdfBlob(invoiceId: string, signal?: AbortSignal): Promise<Blob> {
  const response = await api.get<Blob>(`/invoices/invoices/${invoiceId}/pdf/`, {
    responseType: 'blob',
    signal,
  })
  return response.data
}

export async function openInvoicePdf(invoiceId: string): Promise<void> {
  const blob = await fetchInvoicePdfBlob(invoiceId)
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.target = '_blank'
  anchor.rel = 'noreferrer'
  anchor.click()
  setTimeout(() => URL.revokeObjectURL(url), 60000)
}

export async function sendInvoiceEmail(invoiceId: string, email?: string): Promise<{ detail: string }> {
  const { data } = await api.post<{ detail: string }>(`/invoices/invoices/${invoiceId}/send-email/`, { email })
  return data
}

export async function approveInvoice(invoiceId: string): Promise<Invoice> {
  const { data } = await api.post<Invoice>(`/invoices/invoices/${invoiceId}/approve/`)
  return data
}

export async function markInvoiceSent(invoiceId: string): Promise<Invoice> {
  const { data } = await api.post<Invoice>(`/invoices/invoices/${invoiceId}/mark-sent/`)
  return data
}

export async function getLocalPriceDetail(id: string, date: string, signal: AbortSignal) {
  const { data } = await api.get<{ rows: LocalPriceRow[] }>(`/invoices/invoices/${id}/local-price-detail/`, {
    params: { date }, signal,
  })
  return data.rows
}

export async function previewInvoiceCalculation(invoiceId: string, signal?: AbortSignal): Promise<InvoiceCalculation> {
  const { data } = await api.post<InvoiceCalculation>(`/invoices/invoices/${invoiceId}/calculation-preview/`, {}, { signal })
  return data
}

export async function replaceInvoice(invoiceId: string): Promise<Invoice> {
  const { data } = await api.post<Invoice>(`/invoices/invoices/${invoiceId}/replace/`)
  return data
}

/** Books the outstanding amount as one payment; `paidOn` defaults to today. */
export async function markInvoicePaid(invoiceId: string, paidOn?: string): Promise<Invoice> {
  const { data } = await api.post<Invoice>(`/invoices/invoices/${invoiceId}/mark-paid/`, paidOn ? { paid_on: paidOn } : {})
  return data
}

export async function recordPayment(
  invoiceId: string,
  body: { amount_chf: string; paid_on?: string; note?: string },
): Promise<Invoice> {
  const { data } = await api.post<Invoice>(`/invoices/invoices/${invoiceId}/payments/`, body)
  return data
}

export async function deletePayment(invoiceId: string, paymentId: string): Promise<Invoice> {
  const { data } = await api.delete<Invoice>(`/invoices/invoices/${invoiceId}/payments/${paymentId}/`)
  return data
}

/** Corrects a paid invoice with a credit note: a full reversal (cancels it) or a partial credit. */
export async function correctInvoice(
  invoiceId: string,
  body: { kind: CreditKind; reason: string; amount_chf?: string },
): Promise<CorrectInvoiceResponse> {
  const { data } = await api.post<CorrectInvoiceResponse>(`/invoices/invoices/${invoiceId}/correct/`, body)
  return data
}

export async function listCredits(params?: { zev_id?: string; participant_id?: string; source_invoice_id?: string; status?: CreditStatus }): Promise<Credit[]> {
  return fetchAllPages<Credit>('/invoices/credits/', params)
}

/** Pays out what remains of a credit note (managers). */
export async function refundCredit(creditId: string, body: { refunded_on: string; note?: string }): Promise<Credit> {
  const { data } = await api.post<Credit>(`/invoices/credits/${creditId}/refund/`, body)
  return data
}

/** Queue a render of a credit note whose document is missing (managers). */
export async function generateCreditPdf(creditId: string): Promise<void> {
  await api.post(`/invoices/credits/${creditId}/generate-pdf/`)
}

export async function getCredit(creditId: string): Promise<Credit> {
  const { data } = await api.get<Credit>(`/invoices/credits/${creditId}/`)
  return data
}

/** Fetch the credit note's authenticated PDF blob. */
export async function downloadCreditPdf(creditId: string): Promise<Blob> {
  const response = await api.get<Blob>(`/invoices/credits/${creditId}/pdf/`, { responseType: 'blob' })
  return response.data
}

export async function openCreditPdf(creditId: string): Promise<void> {
  const blob = await downloadCreditPdf(creditId)
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.target = '_blank'
  anchor.rel = 'noreferrer'
  anchor.click()
  setTimeout(() => URL.revokeObjectURL(url), 60000)
}

export async function deleteInvoice(invoiceId: string): Promise<void> {
  await api.delete(`/invoices/invoices/${invoiceId}/`)
}

export async function retryFailedEmail(invoiceId: string, emailLogId: string): Promise<{ detail: string }> {
  const { data } = await api.post<{ detail: string }>(`/invoices/invoices/${invoiceId}/retry-email/${emailLogId}/`)
  return data
}

export async function fetchDashboardStats(): Promise<DashboardStats> {
  const { data } = await api.get<DashboardStats>('/invoices/invoices/dashboard/')
  return data
}

export async function fetchInvoicePdfTemplate(): Promise<PdfTemplateResponse> {
  const { data } = await api.get<PdfTemplateResponse>('/invoices/invoices/pdf-template/')
  return data
}

export async function updateInvoicePdfTemplate(content: string): Promise<PdfTemplateMutationResponse> {
  const { data } = await api.patch<PdfTemplateMutationResponse>('/invoices/invoices/pdf-template/', { content })
  return data
}

export async function fetchContractPdfTemplate(): Promise<PdfTemplateResponse> {
  const { data } = await api.get<PdfTemplateResponse>('/invoices/invoices/contract-pdf-template/')
  return data
}

export async function updateContractPdfTemplate(content: string): Promise<PdfTemplateMutationResponse> {
  const { data } = await api.patch<PdfTemplateMutationResponse>('/invoices/invoices/contract-pdf-template/', { content })
  return data
}

export async function resetInvoicePdfTemplate(): Promise<PdfTemplateMutationResponse> {
  const { data } = await api.delete<PdfTemplateMutationResponse>('/invoices/invoices/pdf-template/')
  return data
}

export async function resetContractPdfTemplate(): Promise<PdfTemplateMutationResponse> {
  const { data } = await api.delete<PdfTemplateMutationResponse>('/invoices/invoices/contract-pdf-template/')
  return data
}

export async function fetchAnnualStatementPdfTemplate(): Promise<PdfTemplateResponse> {
  const { data } = await api.get<PdfTemplateResponse>('/invoices/invoices/annual-statement-pdf-template/')
  return data
}

export async function updateAnnualStatementPdfTemplate(content: string): Promise<PdfTemplateMutationResponse> {
  const { data } = await api.patch<PdfTemplateMutationResponse>('/invoices/invoices/annual-statement-pdf-template/', { content })
  return data
}

export async function resetAnnualStatementPdfTemplate(): Promise<PdfTemplateMutationResponse> {
  const { data } = await api.delete<PdfTemplateMutationResponse>('/invoices/invoices/annual-statement-pdf-template/')
  return data
}

/** Real-PDF preview: runs the same WeasyPrint pipeline as issued documents and
 * returns the raw bytes as a Blob for an object-URL iframe. */
export async function previewPdfTemplateBlob(
  content: string,
  templateType: 'invoice' | 'contract' | 'annual_statement' | 'credit_note',
  signal?: AbortSignal,
): Promise<Blob> {
  const response = await api.post(
    '/invoices/invoices/preview-pdf-template/',
    { content, template_type: templateType, output: 'pdf' },
    { responseType: 'blob', headers: { Accept: 'application/pdf' }, signal },
  )
  return response.data as Blob
}

export async function fetchCreditNotePdfTemplate(): Promise<PdfTemplateResponse> {
  const { data } = await api.get<PdfTemplateResponse>('/invoices/invoices/credit-note-pdf-template/')
  return data
}

export async function updateCreditNotePdfTemplate(content: string): Promise<PdfTemplateMutationResponse> {
  const { data } = await api.patch<PdfTemplateMutationResponse>('/invoices/invoices/credit-note-pdf-template/', { content })
  return data
}

export async function resetCreditNotePdfTemplate(): Promise<PdfTemplateMutationResponse> {
  const { data } = await api.delete<PdfTemplateMutationResponse>('/invoices/invoices/credit-note-pdf-template/')
  return data
}

/** `language` asks for the shipped default in that invoice language (invoice email only). */
export async function fetchEmailTemplate(templateKey: string, language?: string): Promise<EmailTemplateResponse> {
  const { data } = await api.get<EmailTemplateResponse>(`/invoices/invoices/email-template/${templateKey}/`, {
    params: language ? { language } : undefined,
  })
  return data
}

export async function updateEmailTemplate(templateKey: string, subject: string, body: string): Promise<EmailTemplateMutationResponse> {
  const { data } = await api.patch<EmailTemplateMutationResponse>(`/invoices/invoices/email-template/${templateKey}/`, { subject, body })
  return data
}

export async function resetEmailTemplate(templateKey: string): Promise<EmailTemplateMutationResponse> {
  const { data } = await api.delete<EmailTemplateMutationResponse>(`/invoices/invoices/email-template/${templateKey}/`)
  return data
}
