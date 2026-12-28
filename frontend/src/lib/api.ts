import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useState } from 'react'
import { toast } from '../ui/toast'
import { tr } from './i18n'

export class ApiError extends Error {
  constructor(message: string, public status: number, public fields: Record<string, string> = {}, public data: any = {}) { super(message) }
}
const tokenKey = (ref: string) => `booking:${ref}`
export const saveBookingToken = (ref: string, token: string) => sessionStorage.setItem(tokenKey(ref), token)

function headers(url: string): Record<string, string> {
  const ref = url.match(/^\/api\/client\/reservations\/([^/?]+)/)?.[1]
  const token = ref && sessionStorage.getItem(tokenKey(ref))
  return { 'X-Requested-With': 'nuvora', ...(token ? { 'X-Booking-Token': token } : {}) }
}

export async function api<T = any>(url: string, method = 'GET', body?: unknown): Promise<T> {
  const form = body instanceof FormData
  let res: Response
  try {
    res = await fetch(url, { method, headers: { ...headers(url), ...(body && !form ? { 'Content-Type': 'application/json' } : {}) }, body: form ? body : body ? JSON.stringify(body) : undefined })
  } catch { throw new ApiError(tr('No connection. Check your network and try again.'), 0) }
  const data = await res.json().catch(() => null)
  if (!res.ok) throw new ApiError(tr(data?.error ?? 'The server is unavailable. Please try again.'), res.status, data?.fields ?? {}, data ?? {})
  return data as T
}

export async function download(url: string, fallback = 'file') {
  try {
    const res = await fetch(url, { headers: headers(url) })
    if (!res.ok) throw new ApiError((await res.json().catch(() => null))?.error ?? 'Download failed.', res.status)
    const name = res.headers.get('Content-Disposition')?.match(/filename="?([^";]+)/)?.[1] ?? fallback
    const a = document.createElement('a')
    a.href = URL.createObjectURL(await res.blob()); a.download = name; a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 5000)
  } catch (e) { toast(tr((e as Error).message), 'error') }
}

export function useGet<T = any>(url: string | null, opts: { live?: boolean; keep?: boolean } = {}) {
  return useQuery<T, ApiError>({ queryKey: [url], queryFn: () => api<T>(url!), enabled: !!url, refetchInterval: opts.live ? 15000 : false, placeholderData: opts.keep === false ? undefined : keepPreviousData })
}

/** Runs a mutation, refreshes everything on screen, reports the outcome. */
export function useSend() {
  const qc = useQueryClient()
  const [busy, setBusy] = useState(false)
  const send = useCallback(async <T = any>(url: string, method: string, body?: unknown, success?: string, opts: { silent?: boolean } = {}): Promise<T | null> => {
    setBusy(true)
    try {
      const r = await api<T>(url, method, body)
      await qc.invalidateQueries()
      if (success) toast(success)
      return r ?? ({} as T)
    } catch (e) {
      if (opts.silent) throw e
      toast((e as Error).message, 'error')
      return null
    } finally { setBusy(false) }
  }, [qc])
  return { send, busy }
}

export const qs = (o: Record<string, any>) => new URLSearchParams(Object.entries(o).filter(([, v]) => v !== '' && v != null).map(([k, v]) => [k, String(v)])).toString()
