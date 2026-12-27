import React, { useEffect, useState } from 'react'
import { ApiError, put, request, session, useQuery } from '../lib/api'
import { label } from '../lib/format'
import { useTitle } from '../lib/prefs'
import { Link, useSearch } from '../lib/router'
import { Identity } from '../lib/types'
import { Card, ErrorState, LoadingSkeleton, Notice, PageHeader, Segments } from '../ui/kit'
import { Logo } from '../ui/logo'
import { languages, Room, saved, Scenario, Speech, startScenario } from './lab'
import { Workspace, WorkspaceContext } from './shell'

let entering: Promise<void> | null = null
/** Creates the private guest workspace once, however many callers ask. */
const enter = () => session.token ? Promise.resolve() : entering ??= request<{ access_token: string }>('/api/v1/demo/session', { body: {} })
  .then(data => session.start(data.access_token, true)).finally(() => { entering = null })

async function begin(scenario: string, language: Speech) {
  await enter()
  try { return await startScenario(scenario, language) } catch (failure) {
    if ((failure as ApiError).status !== 429 || !(failure as Error).message.includes('scenario limit')) throw failure
    await request('/api/v1/demo/reset', { method: 'POST' })
    return startScenario(scenario, language)
  }
}

/** The guest demo's customer chat on its own page: no sign-in, and the workspace is made in the background. */
export default function Try() {
  useTitle('Try the AI agent')
  const [params, set] = useSearch()
  const event = params.get('case')
  const [language, setLanguage] = useState<Speech>('en')
  const [ready, setReady] = useState(Boolean(session.token))
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState<{ failure: Error; retry: () => void } | null>(null)
  const staff = Boolean(session.token) && !session.guest
  const identity = useQuery<Identity>(ready && !staff ? '/api/v1/auth/me' : null, { fresh: 300_000 })
  // Kept here, because starting the session empties the shared cache while this is on its way.
  const [scenarios, setScenarios] = useState<Scenario[] | Error>()
  const list = () => { setScenarios(undefined); request<Scenario[]>('/api/v1/demo/scenarios').then(setScenarios, setScenarios) }
  useEffect(list, [])
  const member = identity.data?.memberships[0]
  const workspace: Workspace | null = member ? { tenant: member.tenant_id, role: member.role, guest: identity.data!.guest, base: '/api/v1/tenants/' + member.tenant_id } : null
  // A failure here is shown only when a scenario is chosen, which tries again.
  useEffect(() => { if (!ready) enter().then(() => setReady(true), () => {}) }, [ready])

  async function start(scenario: string, speech: Speech) {
    setStarting(true); setError(null)
    try {
      const result = await begin(scenario, speech)
      setReady(true)
      if (workspace) put(`${workspace.base}/operations/cases/${result.event_id}`, result.case)
      if (location.pathname === '/try') set({ case: result.event_id, expired: null }, true)
    } catch (failure) { setError({ failure: failure as Error, retry: () => start(scenario, speech) }) }
    setStarting(false)
  }
  const choose = () => { setError(null); set({ case: null }, true) }
  const plan = event ? saved()[event] : undefined
  const reset = () => plan ? start(plan.scenario, plan.language ?? 'en') : choose()

  let body: React.ReactNode
  if (staff) body = <Card title="You are signed in as staff"><div className="stack"><p>The AI agent chat runs in a separate guest workspace with made-up parcels. Starting it signs you out in this tab.</p>
    <div className="row"><button className="button primary" onClick={() => { session.end(); setReady(false) }}>Start as a guest</button><Link className="button" to="/app">Back to operations</Link></div></div></Card>
  else if (error) body = <Card><ErrorState error={error.failure} retry={error.retry} /></Card>
  else if (starting) body = <Opening />
  else if (event && identity.error && !workspace) body = <Card><ErrorState error={identity.error} retry={identity.reload} /></Card>
  else if (event) body = workspace ? <WorkspaceContext.Provider value={workspace}><Room key={event} event={event} leave={choose} reset={reset} /></WorkspaceContext.Provider> : <Opening />
  else body = <><PageHeader title="Try the AI agent" description="You are a customer whose delivery failed. Choose what went wrong, and Artioq will message you."><Segments name="Chat language" value={language} options={languages} onChange={setLanguage} /></PageHeader>
    {params.get('expired') && <Notice tone="warn">Your last chat expired and its data was deleted. Choose a scenario to start again.</Notice>}
    {Array.isArray(scenarios) ? <div className="scenarios">{scenarios.map(item => <button key={item.id} className="scenario" data-special={item.id === 'lost_response'} onClick={() => start(item.id, language)}><strong>{item.title}</strong><span>{item.summary}</span><small className="muted">Courier reason: {label(item.reason)}</small></button>)}</div>
      : scenarios ? <Card><ErrorState error={scenarios} retry={list} /></Card> : <LoadingSkeleton rows={4} height={90} />}
    <Notice>Reply however you like, but leave out real personal details. The recovery engine is real. The parcel and courier are made up, no real shipment can change, and everything is deleted after three hours.</Notice></>
  return <div className="try"><a className="skip" href="#main">Skip to content</a>
    <header className="topbar"><Link to="/" className="try-home" aria-label="Artioq home"><Logo size={28} /></Link><span className="badge push" data-tone="brand">Simulated courier</span></header>
    <main id="main" className="content">{body}</main></div>
}

/** The chat before its first message has arrived. */
function Opening() {
  const [slow, setSlow] = useState(false)
  useEffect(() => { const timer = setTimeout(() => setSlow(true), 6000); return () => clearTimeout(timer) }, [])
  return <><PageHeader title="Chat with the AI agent" description="Preparing your private chat." />
    <section className="card lab-chat" aria-label="Customer chat"><div className="conversation-head"><div className="row"><span className="avatar" aria-hidden>A</span><div><h2>Artioq</h2><p className="small muted">typing…</p></div></div></div>
      <div className="conversation-body wallpaper"><div className="chat phone"><div className="bubble" data-actor="agent" role="status"><span className="typing"><i /><i /><i /></span><span className="sr-only">Artioq is writing the first message</span></div></div></div>
      {slow && <div className="conversation-foot"><Notice>The free server is waking up. This can take up to a minute.</Notice></div>}</section></>
}
