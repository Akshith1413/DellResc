import { useCallback, useEffect, useRef, useState } from 'react'

export type Payload = Record<string, string>
export type Step = { action: string; payload: Payload }
export type Choice = { label: string; send: string }
export type Msg = {
  id: number; author: 'agent' | 'customer' | 'human'; text: string; at: string
  choices: Choice[] | null; receipt: { action: string; settled_at: string } | null; receipt_id?: string | null
}
export type Row = {
  id: string; awb: string; brand: string; city: string; reason: string; attempt_no: number; customer: string
  language: string; state: string; owner: string; outcome: string | null; why: string | null; disputed: boolean
  channel: string; simulated: boolean; updated_at: string; last: { author: string; text: string } | null
}
export type Entry = {
  id: string; action: string; payload: Payload; state: string; proof: string | null; error: string | null; key: string
  actor: string; at: string; settled_at: string | null; attempts: { kind: string; result: string; ms: number; at: string }[]
}
export type Slots = { date: string; slots: string[] }[]
export type Detail = Row & {
  phone: string; amount: number; item: string; remark: string; filed_address: Payload; saved_address: Payload | null
  attempted_at: string; created_at: string; proposal: Step[]; awaiting: Step[]; expecting: string | null
  reminded_at: string | null; losing_next: boolean; messages: Msg[]; ledger: Entry[]
  timeline: { at: string; who: string; what: string; detail: string }[]
  model_calls: { sent: string; result: unknown; error: string | null; ms: number; at: string }[]; slots: Slots
}

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message) }
}

export async function call<T = any>(path: string, body?: unknown, method = body === undefined ? 'GET' : 'POST'): Promise<T> {
  let r: Response
  try {
    r = await fetch('/api' + path, {
      method, headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'No connection. Check your network and try again.')
  }
  const data = await r.json().catch(() => ({}))
  if (!r.ok) {
    if (r.status === 401 && path.startsWith('/console') && !/login|register|demo/.test(path)) window.dispatchEvent(new Event('signed-out'))
    throw new ApiError(r.status, typeof data.detail === 'string' ? data.detail : 'That did not work. Try again.')
  }
  return data
}

/** Fetches a path now and every `every` ms while the tab is visible. */
export function usePoll<T>(path: string | null, every: number) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState('')
  const live = useRef(path)
  live.current = path
  const load = useCallback(async () => {
    if (!path) return
    try {
      const next = await call<T>(path)
      if (live.current === path) { setData(next); setError('') }
    } catch (e) {
      if (live.current === path) setError((e as Error).message)
    }
  }, [path])
  useEffect(() => {
    setData(null)
    load()
    const timer = setInterval(() => { if (!document.hidden) load() }, every)
    return () => clearInterval(timer)
  }, [load, every])
  return { data, error, reload: load }
}

export const REASONS: Record<string, string> = {
  CUSTOMER_NOT_REACHABLE: 'Not reachable', ADDRESS_ISSUE: 'Address issue', FUTURE_DELIVERY_REQUESTED: 'Asked for later',
  COD_NOT_READY: 'Cash not ready', CUSTOMER_REFUSED: 'Refused',
}
export const LANGS: Record<string, string> = { en: 'English', hinglish: 'Hinglish', hi: 'हिन्दी', ta: 'தமிழ்' }

const IST = 'Asia/Kolkata'
export const time = (iso: string) => new Date(iso).toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit', timeZone: IST })
export const day = (iso: string) =>
  new Date(iso.length === 10 ? iso + 'T12:00:00+05:30' : iso).toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short', timeZone: IST })
export function ago(iso: string) {
  const min = Math.max(0, Math.round((Date.now() - +new Date(iso)) / 60000))
  return min < 1 ? 'now' : min < 60 ? `${min} min` : min < 1440 ? `${Math.round(min / 60)} h` : `${Math.round(min / 1440)} d`
}
