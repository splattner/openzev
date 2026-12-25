import type { BankImport, BankImportResult, BankTransaction, BankTransactionStatus, PaginatedResponse } from '../../types/api'
import { api } from './client'

export const BANK_PAGE_SIZE = 50
export type PaymentOrder = 'payer' | '-payer' | 'amount' | '-amount' | undefined

export async function fetchBankImports(zevId: string, page: number) {
  const { data } = await api.get<PaginatedResponse<BankImport>>('/invoices/bank-imports/', { params: { zev_id: zevId, page } })
  return data
}

export async function importBankFile(zevId: string, file: File): Promise<BankImportResult> {
  const body = new FormData()
  body.append('zev', zevId)
  body.append('file', file)
  const { data } = await api.post<BankImportResult>('/invoices/bank-imports/', body)
  return data
}

export async function fetchBankTransactions(zevId: string, status: BankTransactionStatus, page: number, ordering?: PaymentOrder) {
  const { data } = await api.get<PaginatedResponse<BankTransaction>>('/invoices/bank-transactions/', {
    params: { zev_id: zevId, status, page, ordering },
  })
  return data
}

export async function assignBankTransaction(
  id: string,
  payload: { invoice: string; amount_chf: string; expected_remaining: string },
): Promise<BankTransaction> {
  const { data } = await api.post<BankTransaction>(`/invoices/bank-transactions/${id}/assign/`, payload)
  return data
}

/** Close a payment that belongs to no invoice. The payer's name and text are erased. */
export async function dismissBankTransaction(id: string, note: string, expectedRemaining: string): Promise<BankTransaction> {
  const { data } = await api.post<BankTransaction>(`/invoices/bank-transactions/${id}/dismiss/`, { note, expected_remaining: expectedRemaining })
  return data
}
