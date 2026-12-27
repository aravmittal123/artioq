import { Activity, BarChart3, BookOpen, FlaskConical, Inbox, LayoutDashboard, LogOut, Menu, MessagesSquare, Moon, PanelLeft, PhoneCall, PlayCircle, RotateCcw, Search, Sun, Tags, X } from 'lucide-react'
import React, { createContext, lazy, Suspense, useContext, useEffect, useRef, useState } from 'react'
import { refreshAll, request, session, useQuery } from '../lib/api'
import { useDebounced, usePreference, useTheme } from '../lib/prefs'
import { Link, navigate, usePath } from '../lib/router'
import { time } from '../lib/format'
import { Identity, Report, Role, Row, SystemStatus } from '../lib/types'
import { Logo } from '../ui/logo'
import { ConfirmationDialog, Drawer, ErrorBoundary, ErrorState, LoadingSkeleton, useAction } from '../ui/kit'

export type Workspace = { tenant: string; role: Role; guest: Identity['guest']; base: string }
export const WorkspaceContext = createContext<Workspace>(null!)
export const useWorkspace = () => useContext(WorkspaceContext)

const pages = {
  '': lazy(() => import('./command')), queue: lazy(() => import('./queue')), conversations: lazy(() => import('./conversations')), demo: lazy(() => import('./lab')),
  voice: lazy(() => import('./voice')), analytics: lazy(() => import('./analytics')), evaluation: lazy(() => import('./evaluation')), integrations: lazy(() => import('./integrations')),
  brands: lazy(() => import('./brands')), guide: lazy(() => import('./guide')),
}
const groups = [
  ['Overview', [['', 'Command center', LayoutDashboard]]],
  ['Operations', [['queue', 'NDR queue', Inbox], ['conversations', 'Conversations', MessagesSquare], ['voice', 'Voice recovery', PhoneCall], ['demo', 'Customer demo lab', PlayCircle]]],
  ['Intelligence', [['analytics', 'Analytics', BarChart3], ['evaluation', 'Evaluation lab', FlaskConical]]],
  ['System', [['integrations', 'Integration health', Activity], ['brands', 'Brand policies', Tags]]],
] as const
const titles = Object.fromEntries(groups.flatMap(([, items]) => items.map(([key, name]) => [key, name]))) as Record<string, string>

export default function Console() {
  const identity = useQuery<Identity>('/api/v1/auth/me', { fresh: 300_000 })
  const [choice, choose] = usePreference('workspace', '')
  if (identity.error && !identity.data) return <main className="gate"><div className="card gate-card"><ErrorState error={identity.error} retry={identity.reload} /><button className="button" onClick={() => { session.end(); navigate('/') }}>Leave</button></div></main>
  if (!identity.data) return <main className="gate"><div className="card gate-card"><Logo /><LoadingSkeleton rows={4} text="Opening your workspace" /></div></main>
  const { memberships, guest } = identity.data
  const membership = memberships.find(item => item.tenant_id === choice) ?? memberships[0]
  if (!membership) return <main className="gate"><div className="card gate-card"><Logo /><p>Your account has no workspace yet. Ask an administrator to add you.</p><button className="button" onClick={() => { session.end(); navigate('/signin') }}>Sign out</button></div></main>
  const workspace = { tenant: membership.tenant_id, role: membership.role, guest, base: '/api/v1/tenants/' + membership.tenant_id }
  return <WorkspaceContext.Provider value={workspace} key={workspace.tenant}><Shell identity={identity.data} choose={choose} /></WorkspaceContext.Provider>
}

function Navigation({ current, guest, close, attention }: { current: string; guest: boolean; close?: () => void; attention?: number }) {
  return <nav className="nav" aria-label="Main">{groups.map(([name, items]) => <React.Fragment key={name}><h2>{name}</h2>
    {items.filter(([key]) => key !== 'demo' || guest).map(([key, text, Icon]) => <Link key={key} to={'/app' + (key && '/' + key)} aria-current={current === key ? 'page' : undefined} onClick={close} title={text}>
      <Icon size={18} aria-hidden /><span className="label">{text}</span>{key === 'conversations' && !!attention && <span className="badge count" data-tone="warn" title="Need a person">{attention}<span className="sr-only"> need a person</span></span>}</Link>)}</React.Fragment>)}</nav>
}

function Shell({ identity, choose }: { identity: Identity; choose: (value: string) => void }) {
  const { tenant, guest, base } = useWorkspace()
  const path = usePath()
  const key = path.split('/')[2] ?? ''
  const Page = pages[key as keyof typeof pages]
  const [collapsed, collapse] = usePreference('sidebar', 'open')
  const [theme, toggleTheme] = useTheme()
  const [menu, setMenu] = useState(false)
  const [palette, setPalette] = useState(false)
  const { data: status } = useQuery<SystemStatus>('/api/v1/system/status', { poll: 120_000, fresh: 60_000 })
  const { data: report } = useQuery<Report>(base + '/operations/analytics', { poll: 60_000, fresh: 30_000 })
  const main = useRef<HTMLElement>(null)
  const first = useRef(true)
  const title = titles[key] ?? (key === 'guide' ? 'How to evaluate Artioq' : 'Page not found')

  useEffect(() => { document.title = title + ' · Artioq'; if (first.current) first.current = false; else main.current?.focus({ preventScroll: true }) }, [key])
  useEffect(() => {
    const open = (event: KeyboardEvent) => { if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') { event.preventDefault(); setPalette(true) } }
    window.addEventListener('keydown', open); return () => window.removeEventListener('keydown', open)
  }, [])
  const leave = () => { session.end(); navigate('/') }
  const foot = (close?: () => void) => <div className="nav-foot">
    <Link to="/app/guide" onClick={close} title="How it works"><BookOpen size={18} aria-hidden /><span className="label">How to evaluate</span></Link>
    <button onClick={toggleTheme} title="Change theme">{theme === 'dark' ? <Sun size={18} aria-hidden /> : <Moon size={18} aria-hidden />}<span className="label">{theme === 'dark' ? 'Light theme' : 'Dark theme'}</span></button>
    <button onClick={leave} title={guest ? 'Leave the demo' : 'Sign out'}><LogOut size={18} aria-hidden /><span className="label">{guest ? 'Leave the demo' : 'Sign out'}</span></button>
  </div>
  return <div className="shell" data-collapsed={collapsed === 'closed'}>
    <a className="skip" href="#main">Skip to content</a>
    <aside className="sidebar"><Link to="/" className="nav-brand" aria-label="Artioq home"><Logo /></Link><Navigation current={key} guest={Boolean(guest)} attention={report?.now.review} />{foot()}</aside>
    <Drawer open={menu} onClose={() => setMenu(false)} name="Menu" side="left"><div style={{ display: 'flex', flexDirection: 'column', minHeight: '100%' }}>
      <div className="row between" style={{ padding: '10px 14px 0 20px' }}><Logo /><button className="button icon quiet" onClick={() => setMenu(false)} aria-label="Close menu"><X size={19} aria-hidden /></button></div>
      <Navigation current={key} guest={Boolean(guest)} close={() => setMenu(false)} attention={report?.now.review} />{foot(() => setMenu(false))}</div></Drawer>
    <div>
      <header className="topbar">
        <button className="button icon quiet menu-button" onClick={() => setMenu(true)} aria-label="Open menu"><Menu size={20} aria-hidden /></button>
        <button className="button icon quiet hide-small" style={{ marginLeft: -10 }} onClick={() => collapse(collapsed === 'closed' ? 'open' : 'closed')} aria-label={collapsed === 'closed' ? 'Expand sidebar' : 'Collapse sidebar'}><PanelLeft size={18} aria-hidden /></button>
        <div className="crumbs">{identity.memberships.length > 1 ? <select className="input" style={{ width: 'auto', minHeight: 32 }} aria-label="Workspace" value={tenant} onChange={event => choose(event.target.value)}>{identity.memberships.map((item, index) => <option key={item.tenant_id} value={item.tenant_id}>Workspace {index + 1} ({item.role})</option>)}</select>
          : <span>{guest ? 'Demo workspace' : 'Operations'}</span>}<span aria-hidden>/</span><strong className="clip">{title}</strong></div>
        <button className="button compact command push" onClick={() => setPalette(true)}><Search size={15} aria-hidden /><span>Search</span><b className="sr-only"> shipments and pages</b><kbd aria-hidden>Ctrl K</kbd></button>
        {status && <span className="badge hide-small" data-tone={guest ? 'brand' : status.environment === 'production' ? 'good' : 'info'} title={'Revision ' + status.revision}>{guest ? 'Simulated courier' : status.environment === 'production' ? 'Live' : 'Development'}</span>}
        <span className="small muted clip hide-small" style={{ maxWidth: 190 }}>{guest ? guest.name : identity.email}</span>
      </header>
      {guest && <DemoModeBanner expires={guest.expires_at} />}
      <main id="main" className="content" ref={main} tabIndex={-1} style={{ outline: 'none' }}><ErrorBoundary resetKey={path}>
        <Suspense fallback={<LoadingSkeleton rows={6} height={64} />}>{Page ? <Page /> : <div className="empty"><h3>This page does not exist</h3><Link className="button" to="/app">Open the command center</Link></div>}</Suspense></ErrorBoundary></main>
    </div>
    <Palette open={palette} close={() => setPalette(false)} guest={Boolean(guest)} />
  </div>
}

function DemoModeBanner({ expires }: { expires: string }) {
  const [asking, setAsking] = useState(false)
  const { busy, run } = useAction()
  return <aside className="demo-banner" aria-label="Demo mode"><FlaskConical size={17} aria-hidden /><p><strong>Private demo.</strong> The data is synthetic and the courier is simulated. <span className="demo-more">The recovery engine is real. </span>Your workspace is deleted after {time(expires)} IST.</p>
    <Link className="button compact primary" to="/app/demo">Try a conversation</Link><button className="button compact" onClick={() => setAsking(true)}><RotateCcw size={14} aria-hidden />Reset</button>
    <ConfirmationDialog open={asking} title="Reset your demo?" confirm="Reset demo" busy={busy} onClose={() => setAsking(false)} onConfirm={() => run(async () => { await request('/api/v1/demo/reset', { method: 'POST' }); sessionStorage.removeItem('artioq:lab'); setAsking(false); navigate('/app'); refreshAll() }, 'Your demo is back to its starting data.')}>
      Your conversations and changes are replaced with fresh synthetic data. No other workspace is affected.</ConfirmationDialog></aside>
}

function Palette({ open, close, guest }: { open: boolean; close: () => void; guest: boolean }) {
  const { base } = useWorkspace()
  const ref = useRef<HTMLDialogElement>(null)
  const [words, setWords] = useState('')
  const term = useDebounced(words.trim())
  const { data } = useQuery<{ items: Row[] }>(open && term.length > 1 ? `${base}/operations/queue?limit=6&q=${encodeURIComponent(term)}` : null)
  useEffect(() => { if (open) { setWords(''); ref.current?.showModal() } else ref.current?.close() }, [open])
  const found = [...groups.flatMap(([, items]) => items.filter(([key]) => key !== 'demo' || guest).map(([key, name]) => ({ to: '/app' + (key && '/' + key), name, note: 'Page' }))), { to: '/app/guide', name: 'How to evaluate', note: 'Page' }].filter(item => item.name.toLowerCase().includes(words.trim().toLowerCase()))
  const items = [...found, ...(term.length > 1 ? data?.items ?? [] : []).map(row => ({ to: '/app/queue?case=' + row.event_id, name: row.awb, note: row.brand ?? 'Shipment' }))]
  return <dialog ref={ref} className="dialog" aria-label="Search" onCancel={event => { event.preventDefault(); close() }} onClick={event => { if (event.target === ref.current) close() }}>
    <form onSubmit={event => { event.preventDefault(); if (items[0]) { navigate(items[0].to); close() } }}><label className="searchbox"><span className="sr-only">Search shipments and pages</span><Search size={16} aria-hidden /><input className="input" autoFocus value={words} onChange={event => setWords(event.target.value)} placeholder="AWB, brand or page" /></label></form>
    <div className="palette-list">{items.map(item => <Link key={item.to} to={item.to} onClick={close}>{item.name}<small>{item.note}</small></Link>)}{!items.length && <p className="muted" style={{ padding: 10 }}>Nothing matches.</p>}</div>
  </dialog>
}
