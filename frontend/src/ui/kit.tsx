import { AlertTriangle, CheckCircle2, CircleDashed, Clock, Info, RefreshCw, Search, X, XCircle } from 'lucide-react'
import React, { createContext, useCallback, useContext, useEffect, useId, useRef, useState } from 'react'
import { ApiError } from '../lib/api'
import { ago, label } from '../lib/format'

export type Tone = 'good' | 'warn' | 'bad' | 'info' | 'brand' | 'neutral'

const tones: Record<string, Tone> = {
  RESOLVED: 'good', verified: 'good', observed_match: 'good', healthy: 'good', completed: 'good', confirmed: 'good',
  AWAITING_CONFIRMATION: 'info', CONTACTED: 'info', COLLECTING: 'info', active: 'info', synchronizing: 'info', configured: 'brand', simulated: 'brand', AI: 'brand',
  NEEDS_REVIEW: 'warn', HUMAN_OWNED: 'warn', HUMAN: 'warn', uncertain: 'warn', degraded: 'warn', stale: 'warn', pending: 'warn', dispatch_uncertain: 'warn', reconciliation_required: 'warn',
  rejected: 'bad', failed: 'bad', unavailable: 'bad', blocked: 'bad',
}
const icons = { good: CheckCircle2, warn: AlertTriangle, bad: XCircle, info: Clock, brand: CircleDashed, neutral: CircleDashed }

/** A word and an icon always carry the state. Color only supports them. */
export function StatusBadge({ value, tone, children }: { value: string; tone?: Tone; children?: React.ReactNode }) {
  const kind = tone ?? tones[value] ?? 'neutral'
  const Icon = icons[kind]
  return <span className="badge" data-tone={kind}><Icon size={13} aria-hidden />{children ?? label(value)}</span>
}

/** While the courier's answer is unknown, "awaiting confirmation" would wrongly blame the customer. */
export function CaseBadge({ state, verified, uncertain, optedOut, simulated }: { state: string; simulated?: boolean; verified?: boolean; uncertain?: boolean; optedOut?: boolean }) {
  if (optedOut) return <StatusBadge value="OPTED_OUT" />
  if (uncertain && state !== 'HUMAN_OWNED') return <StatusBadge value="uncertain">Checking with courier</StatusBadge>
  if (simulated && state === 'CONTACTED') return <StatusBadge value="simulated">Simulated message only</StatusBadge>
  return verified ? <StatusBadge value="verified">Verified at courier</StatusBadge> : <StatusBadge value={state} />
}
export function PageHeader({ title, description, children }: { title: string; description?: React.ReactNode; children?: React.ReactNode }) {
  return <header className="page-head"><div><h1>{title}</h1>{description && <p>{description}</p>}</div>{children && <div className="page-actions">{children}</div>}</header>
}

export function Card({ title, description, actions, children, className = '', flush = false, level: Level = 'h2' }: {
  title?: React.ReactNode; description?: React.ReactNode; actions?: React.ReactNode; children: React.ReactNode; className?: string; flush?: boolean; level?: 'h2' | 'h3'
}) {
  return <section className={'card ' + className}>
    {title && <div className="card-head"><div><Level>{title}</Level>{description && <p>{description}</p>}</div>{actions && <div className="card-actions">{actions}</div>}</div>}
    {flush ? children : <div className="card-body">{children}</div>}
  </section>
}

export function EmptyState({ title, children, action }: { title: string; children?: React.ReactNode; action?: React.ReactNode }) {
  return <div className="empty" role="status"><h3>{title}</h3>{children && <p>{children}</p>}{action}</div>
}
export function ErrorState({ error, retry }: { error: ApiError | Error; retry?: () => void }) {
  return <div className="empty" role="alert"><AlertTriangle size={22} aria-hidden /><h3>This could not be loaded</h3><p>{error.message}</p>{retry && <button className="button" onClick={retry}>Try again</button>}</div>
}
export function Notice({ tone = 'info', children }: { tone?: Tone; children: React.ReactNode }) {
  const Icon = tone === 'info' ? Info : icons[tone]
  return <div className="notice" data-tone={tone} role={tone === 'bad' ? 'alert' : undefined}><Icon size={16} aria-hidden /><div>{children}</div></div>
}
export function Skeleton({ height = 16, width = '100%' }: { height?: number; width?: number | string }) { return <div className="skeleton" style={{ height, width }} /> }
export function LoadingSkeleton({ rows = 5, height = 38, text = 'Loading' }: { rows?: number; height?: number; text?: string }) {
  const [slow, setSlow] = useState(false)
  useEffect(() => { const timer = setTimeout(() => setSlow(true), 5000); return () => clearTimeout(timer) }, [])
  return <div className="stack-small" role="status"><span className={slow ? 'muted small' : 'sr-only'}>{slow ? 'Still loading. The free server can take up to a minute to wake up.' : text}</span>
    {Array.from({ length: rows }, (_, index) => <Skeleton key={index} height={height} />)}</div>
}

export function Tooltip({ text, children, shift }: { text: string; children?: React.ReactNode; shift?: string }) {
  const id = useId()
  return <span className="tip" style={shift ? { '--shift': shift } as React.CSSProperties : undefined}><button type="button" aria-describedby={id}>{children ?? <Info size={14} aria-hidden />}{!children && <span className="sr-only">Definition</span>}</button><span role="tooltip" id={id}>{text}</span></span>
}

export function Freshness({ at, loading, reload }: { at: number; loading: boolean; reload: () => void }) {
  const [, tick] = useState(0)
  useEffect(() => { const timer = setInterval(() => tick(value => value + 1), 30_000); return () => clearInterval(timer) }, [])
  return <span className="row small muted"><span>{at ? `Updated ${ago(at)}` : 'Loading'}</span>
    <button className="button icon" onClick={reload} disabled={loading} aria-label="Refresh"><RefreshCw size={16} className={loading ? 'spin' : ''} aria-hidden /></button></span>
}

export function SearchBox({ value, onChange, placeholder }: { value: string; onChange: (value: string) => void; placeholder: string }) {
  return <label className="searchbox"><span className="sr-only">{placeholder}</span><Search size={16} aria-hidden /><input className="input" type="search" value={value} placeholder={placeholder} onChange={event => onChange(event.target.value)} /></label>
}

export function Segments<T extends string>({ value, options, onChange, name }: { value: T; options: readonly (readonly [T, string])[]; onChange: (value: T) => void; name: string }) {
  return <div className="segments" role="group" aria-label={name}>{options.map(([key, text]) => <button key={key} type="button" aria-pressed={key === value} onClick={() => onChange(key)}>{text}</button>)}</div>
}
export function Tabs<T extends string>({ value, options, onChange, name }: { value: T; options: readonly (readonly [T, string])[]; onChange: (value: T) => void; name: string }) {
  return <div className="tabs" role="group" aria-label={name}>{options.map(([key, text]) => <button key={key} type="button" aria-pressed={key === value} onClick={() => onChange(key)}>{text}</button>)}</div>
}

/** The native dialog element traps focus, closes on Escape and returns focus when it closes. */
export function Drawer({ open, onClose, name, side = 'right', children }: { open: boolean; onClose: () => void; name: string; side?: 'left' | 'right'; children: React.ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current
    if (open && dialog && !dialog.open) { dialog.showModal(); document.body.style.overflow = 'hidden' }
    if (!open && dialog?.open) dialog.close()
    return () => { document.body.style.overflow = '' }
  }, [open])
  if (!open) return null
  return <dialog ref={ref} className={'drawer ' + side} aria-label={name} onCancel={event => { event.preventDefault(); onClose() }} onClick={event => { if (event.target === ref.current) onClose() }}>{children}</dialog>
}

export function ConfirmationDialog({ open, title, children, confirm, danger, busy, onConfirm, onClose }: {
  open: boolean; title: string; children: React.ReactNode; confirm: string; danger?: boolean; busy?: boolean; onConfirm: () => void; onClose: () => void
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => { if (open) ref.current?.showModal(); else ref.current?.close() }, [open])
  return <dialog ref={ref} className="dialog" aria-labelledby="confirm-title" onCancel={event => { event.preventDefault(); onClose() }}>
    <div className="stack"><h2 id="confirm-title">{title}</h2><div className="muted">{children}</div>
      <div className="row" style={{ justifyContent: 'flex-end' }}><button className="button" onClick={onClose}>Cancel</button><button className={'button ' + (danger ? 'danger' : 'primary')} disabled={busy} onClick={onConfirm}>{confirm}</button></div></div>
  </dialog>
}

type Toast = { id: number; tone: Tone; text: string }
const ToastContext = createContext<(text: string, tone?: Tone) => void>(() => {})
export const useToast = () => useContext(ToastContext)
export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<Toast[]>([])
  const next = useRef(0)
  const dismiss = (id: number) => setItems(list => list.filter(item => item.id !== id))
  const show = useCallback((text: string, tone: Tone = 'good') => {
    const id = ++next.current
    setItems(list => [...list.slice(-2), { id, tone, text }])
    setTimeout(() => dismiss(id), 6000)
  }, [])
  return <ToastContext.Provider value={show}>{children}<div className="toasts" role="status" aria-live="polite">{items.map(item => { const Icon = icons[item.tone]
    return <div className="toast" key={item.id}><Icon size={17} className={item.tone === 'bad' ? 'bad' : 'good'} aria-hidden /><span>{item.text}</span><button onClick={() => dismiss(item.id)} aria-label="Dismiss"><X size={15} aria-hidden /></button></div> })}</div></ToastContext.Provider>
}

/** Runs one action at a time and reports a failure once. */
export function useAction() {
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  const run = useCallback(async <T,>(action: () => Promise<T>, done?: string): Promise<T | undefined> => {
    setBusy(true)
    try { const value = await action(); if (done) toast(done); return value }
    catch (failure) { toast((failure as Error).message, 'bad') }
    finally { setBusy(false) }
  }, [toast])
  return { busy, run }
}

export class ErrorBoundary extends React.Component<{ children: React.ReactNode; resetKey?: string }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  componentDidUpdate(previous: { resetKey?: string }) { if (this.state.failed && previous.resetKey !== this.props.resetKey) this.setState({ failed: false }) }
  render() {
    return this.state.failed ? <div className="empty" role="alert"><AlertTriangle size={22} aria-hidden /><h3>This page stopped working</h3><p>Your data is safe. Reload to continue.</p><button className="button" onClick={() => location.reload()}>Reload</button></div> : this.props.children
  }
}
