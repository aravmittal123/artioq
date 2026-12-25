import { useCallback, useEffect, useState } from 'react'

const TOKEN = 'artioq_token'
let token = sessionStorage.getItem(TOKEN) || ''
let expired: () => void = () => {}

export const session = {
  get token() { return token },
  get guest() { return sessionStorage.getItem('artioq_guest') === '1' },
  start(value: string, guest: boolean) { cache.clear(); token = value; sessionStorage.setItem('artioq_guest', guest ? '1' : '0'); sessionStorage.setItem(TOKEN, value) },
  end() { cache.clear(); token = ''; sessionStorage.removeItem(TOKEN) },
  onExpired(handler: () => void) { expired = handler },
}

export class ApiError extends Error {
  constructor(readonly status: number, message: string) { super(message) }
}

const messages: Record<number, string> = {
  403: 'You do not have access to this.', 404: 'This record no longer exists.',
  409: 'That is not available in the current recovery state.', 422: 'Check the form values and try again.',
  429: 'Too many requests. Wait a minute and try again.',
}

export async function request<T>(path: string, options: { body?: unknown; method?: string; signal?: AbortSignal } = {}): Promise<T> {
  const used = token
  let response: Response
  try {
    response = await fetch(path, {
      method: options.method ?? (options.body === undefined ? 'GET' : 'POST'), signal: options.signal, cache: 'no-store',
      headers: { ...(used ? { Authorization: 'Bearer ' + used } : {}), ...(options.body === undefined ? {} : { 'Content-Type': 'application/json' }) },
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
    })
  } catch (failure) {
    if ((failure as Error).name === 'AbortError') throw failure
    throw new ApiError(0, 'The server could not be reached. Check your connection and try again.')
  }
  if (response.status === 401 && used && used === token) expired()
  if (!response.ok) {
    const detail = await response.json().then(value => value.detail, () => null)
    throw new ApiError(response.status, typeof detail === 'string' && [409, 429, 503].includes(response.status) ? detail
      : messages[response.status] ?? 'The request could not be completed. Try again.')
  }
  return response.json()
}

type Entry = { data?: unknown; at: number; error?: ApiError; pending?: Promise<void>; abort?: AbortController; listeners: Set<() => void> }
const cache = new Map<string, Entry>()

function entry(path: string) {
  let value = cache.get(path)
  if (!value) cache.set(path, value = { at: 0, listeners: new Set() })
  return value
}

/** One request at a time for each address, however many components ask for it. */
function load(path: string) {
  const target = entry(path)
  if (target.pending) return target.pending
  target.abort = new AbortController()
  const notify = () => target.listeners.forEach(listener => listener())
  target.pending = request(path, { signal: target.abort.signal }).then(
    data => { target.data = data; target.at = Date.now(); target.error = undefined },
    failure => { if (failure.name !== 'AbortError') target.error = failure },
  ).finally(() => { target.pending = undefined; notify() })
  notify()
  return target.pending
}

export function put(path: string, data: unknown) {
  const target = entry(path)
  target.data = data; target.at = Date.now(); target.error = undefined
  target.listeners.forEach(listener => listener())
}

/** Refetch what is on screen and forget the rest. */
export function refreshAll() {
  for (const [path, value] of cache) value.listeners.size ? load(path) : cache.delete(path)
}

export type Query<T> = { data?: T; error?: ApiError; loading: boolean; at: number; reload: () => void }

export function useQuery<T>(path: string | null, { poll = 0, fresh = 8000 } = {}): Query<T> {
  const [, render] = useState(0)
  useEffect(() => {
    if (!path) return
    const target = entry(path)
    const listener = () => render(value => value + 1)
    target.listeners.add(listener)
    if (Date.now() - target.at > fresh) load(path)
    // A hidden tab does not poll.
    const timer = poll ? window.setInterval(() => { if (!document.hidden) load(path) }, poll) : 0
    return () => {
      target.listeners.delete(listener); window.clearInterval(timer)
      if (!target.listeners.size && target.pending) target.abort?.abort()
    }
  }, [path, poll, fresh])
  const target = path ? cache.get(path) : undefined
  const reload = useCallback(() => { if (path) load(path) }, [path])
  return { data: target?.data as T | undefined, error: target?.error, at: target?.at ?? 0, reload, loading: Boolean(path) && (!target || Boolean(target.pending) || (!target.data && !target.error)) }
}
