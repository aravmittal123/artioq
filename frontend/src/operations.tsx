import React, { useEffect, useRef, useState } from 'react'
import { VoiceEligibility, VoicePage } from './voice'

type Membership = { tenant_id: string; role: string }
type Identity = { email: string; memberships: Membership[] }
type Row = { event_id: string; shipment_id: string; awb: string; brand: string | null; reason: string; occurred_at: string; attempt: number; state: string; owner: string | null; conversation_id: string | null; payment_mode: string | null }
type Overview = { events: number; conversations: number; resolved: number; contacted: number; rescued: number; rescued_percent: number | null; resolved_percent: number | null; median_minutes_to_rescue: number | null; call_cost_per_rescue_paise: number | null; needs_attention: number; reasons: Record<string, number>; trend: { day: string; count: number }[] }
type Detail = Row & { opted_out: boolean; messages: { id: string; actor: string; text: string; at: string }[]; proposal: { id: string; action: string; confirmation: string; operation: string | null } | null }
type Event = { type: string; at: string; data: { status?: string; owner?: string } }
type Health = { status: string; next_page: number | null; last_completed_scan_at: string | null; uncertain_writes: number; reconciled_operations: number; metrics: { requests: number; rate_limited: number; retries: number } | null }
type VoiceCall = { id: string; conversation_id: string; status: string; scheduled_at: string; answered_at: string | null; ended_at: string | null }
type Capabilities = { voice_simulator_enabled?: boolean; ai_clarification_configured: boolean; messaging_channel: string; outreach_mode: string; observations: Record<string, { status: string; observed_at: string }> }
const pages = ['Overview', 'NDR queue', 'Conversations', 'Voice calls', 'Integration health'] as const
type Page = typeof pages[number]
export const text = (value: string) => value.toLowerCase().replace(/_/g, ' ').replace(/^./, c => c.toUpperCase())
export const date = (value: string) => new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata' }).format(new Date(value))

const duration = (minutes: number) => minutes < 90 ? `${Math.round(minutes)} min` : `${(minutes / 60).toFixed(1)} h`

export function Operations({ token, signOut }: { token: string; signOut: () => void }) {
  const [page, setPage] = useState<Page>('Overview')
  const [identity, setIdentity] = useState<Identity>()
  const [tenant, setTenant] = useState('')
  const [summary, setSummary] = useState<Overview>()
  const [rows, setRows] = useState<Row[]>([])
  const [total, setTotal] = useState(0)
  const [search, setSearch] = useState('')
  const [state, setState] = useState('')
  const [reason, setReason] = useState('')
  const [sort, setSort] = useState('newest')
  const [offset, setOffset] = useState(0)
  const [messageOffset, setMessageOffset] = useState(0)
  const [filters, setFilters] = useState({ brand: '', owner: '', channel: '', language: '', from_date: '', to_date: '' })
  const [selection, setSelection] = useState<Row>()
  const [selected, setSelected] = useState<Detail>()
  const [timeline, setTimeline] = useState<Event[]>([])
  const [health, setHealth] = useState<Health>()
  const [voiceCalls, setVoiceCalls] = useState<VoiceCall[]>([])
  const [capabilities, setCapabilities] = useState<Capabilities>()
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [detailError, setDetailError] = useState('')
  const [refresh, setRefresh] = useState(0)
  const [message, setMessage] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [attemptDate, setAttemptDate] = useState('')
  const [slot, setSlot] = useState('morning')
  const [link, setLink] = useState('')
  const detailHeading = useRef<HTMLHeadingElement>(null)
  const queueTrigger = useRef<HTMLButtonElement | null>(null)
  const base = '/api/v1/tenants/' + encodeURIComponent(tenant)

  async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
    const response = await fetch(path, { ...options, cache: 'no-store',
      headers: { Authorization: 'Bearer ' + token, ...(options.body ? { 'Content-Type': 'application/json' } : {}) } })
    if (response.status === 401) signOut()
    if (!response.ok) throw new Error(response.status === 403 ? 'You no longer have access to this workspace.'
      : response.status === 409 ? 'This action is unavailable in the current recovery state.'
      : response.status === 422 ? 'Check the form values and try again.' : 'Unable to complete the request. Try again.')
    return response.json()
  }

  useEffect(() => {
    let active = true
    api<Identity>('/api/v1/auth/me').then(user => {
      if (active) { setIdentity(user); setTenant(user.memberships[0]?.tenant_id || ''); setLoading(false) }
    }).catch(error => { if (active) { setError(error.message); setLoading(false) } })
    return () => { active = false }
  }, [token])

  useEffect(() => {
    if (!tenant) return
    let active = true
    async function load() {
      try {
        if (page === 'Voice calls') {
          // The voice page loads its own records.
        } else if (page === 'Integration health') {
          const [value, config] = await Promise.all([api<Health>(base + '/integrations/tms'),
            api<Capabilities>(base + '/operations/capabilities')])
          const calls = config.voice_simulator_enabled ? await api<VoiceCall[]>(base + '/voice-simulator/calls') : []
          if (active) { setHealth(value); setCapabilities(config); setVoiceCalls(calls) }
        } else {
          const params = new URLSearchParams({ q: search, state, reason, sort, offset: String(page === 'Overview' ? 0 : offset),
            limit: page === 'Overview' ? '8' : '25', conversations: String(page === 'Conversations') })
          for (const [key, value] of Object.entries(filters)) if (value) params.set(key, value)
          const [totals, queue] = await Promise.all([
            api<Overview>(base + '/operations/overview'),
            api<{ total: number; items: Row[] }>(base + '/operations/queue?' + params),
          ])
          if (active) { setSummary(totals); setRows(queue.items); setTotal(queue.total) }
        }
        if (active) setError('')
      } catch (failure) { if (active) setError((failure as Error).message) }
      finally { if (active) setLoading(false) }
    }
    setLoading(true)
    const debounce = window.setTimeout(load, 180)
    const timer = window.setInterval(load, 15000)
    return () => { active = false; clearTimeout(debounce); clearInterval(timer) }
  }, [tenant, page, search, state, reason, sort, offset, refresh, filters])

  useEffect(() => {
    if (!selection || !tenant) return
    let active = true
    const load = () => Promise.all([
      api<Detail & { has_older_messages: boolean }>(base + '/operations/queue/' + selection.event_id + '?message_offset=' + messageOffset),
      api<Event[]>(base + '/shipments/' + selection.shipment_id + '/timeline'),
    ]).then(([record, events]) => {
      if (active) { setSelected(record); setTimeline(events); setDetailError('') }
    }).catch(failure => { if (active) setDetailError(failure.message) })
    load()
    const interval = window.setInterval(load, 15000)
    return () => { active = false; clearInterval(interval) }
  }, [tenant, selection, refresh, messageOffset])

  useEffect(() => {
    if (selection) detailHeading.current?.focus()
  }, [selection])

  function open(row?: Row, trigger?: HTMLButtonElement) {
    if (trigger) queueTrigger.current = trigger
    setMessageOffset(0)
    setSelection(row); setSelected(undefined); setTimeline([]); setDetailError(''); setNotice(''); setLink(''); setMessage('')
  }

  async function perform(path: string, payload?: object, after?: (data: { chat_path?: string; status?: string }) => void) {
    setBusy(true); setNotice('')
    try {
      const data = await api<{ chat_path?: string; status?: string }>(base + path,
        { method: 'POST', body: payload ? JSON.stringify(payload) : undefined })
      after?.(data)
      setRefresh(value => value + 1)
    } catch (failure) { setNotice((failure as Error).message) }
    finally { setBusy(false) }
  }

  const visible = rows
  return <div className="ops-shell">
    <a className="skip-link" href="#workspace">Skip to workspace</a>
    <aside className="ops-sidebar">
      <div className="ops-brand"><span className="brand-mark">A</span><span>Artioq<small>SMART LOGISTICS</small></span></div>
      <nav aria-label="Operations">{pages.map((label, index) => <button key={label}
        aria-current={page === label ? 'page' : undefined} className={page === label ? 'active' : ''}
        onClick={() => { setPage(label); setOffset(0); setState(''); setReason(''); setSearch(''); open() }}>
        <span aria-hidden>{['◫', '▤', '◉', '◍', '◇'][index]}</span>{label}</button>)}</nav>
      <div className="ops-foot">Operations workspace</div>
    </aside>
    <main id="workspace" className="ops-content">
      <div className="ops-top"><span>Workspace <b>/</b> {page}</span><div>
        {identity && identity.memberships.length > 1 && <select aria-label="Workspace tenant" value={tenant} onChange={e => {
          setTenant(e.target.value); setRows([]); setCapabilities(undefined); setVoiceCalls([]); setSummary(undefined); setHealth(undefined); setOffset(0); open()
        }}>{identity.memberships.map((m, i) => <option key={m.tenant_id} value={m.tenant_id}>Workspace {i + 1} · {m.role}</option>)}</select>}
        <span className="ops-email">{identity?.email}</span><button className="ops-secondary" onClick={signOut}>Sign out</button>
      </div></div>
      <section className="ops-heading"><div><h1>{page === 'Overview' ? 'Delivery recovery' : page}</h1>
        <p>{page === 'Overview' ? 'Monitor delivery exceptions and recovery progress.' : page === 'Voice calls'
          ? 'Genuine provider calls, credit limits and safety controls.' : page === 'Integration health'
          ? 'Dellivery synchronization and write verification.' : 'Inspect failed deliveries and manage recovery.'}</p></div>
        <button className="ops-secondary" onClick={() => setRefresh(value => value + 1)} disabled={!tenant}>Refresh</button>
      </section>
      {error && <p role="alert" className="ops-alert">{error}</p>}
      {!loading && identity && !tenant && <p className="ops-panel">Your account has no assigned workspace.</p>}
      {loading && !summary && !health && page !== 'Voice calls' && <p role="status" className="ops-panel">Loading workspace…</p>}
      {page === 'Overview' && summary && <section className="ops-stats" aria-label="Recovery metrics">
        {[['NDR events', summary.events], ['Conversations', summary.conversations], ['Resolved', summary.resolved], ['Needs attention', summary.needs_attention]].map(([label, number]) =>
          <article key={label}><span>{label}</span><strong>{Number(number).toLocaleString('en-IN')}</strong></article>)}
        {[['Contacted', summary.contacted.toLocaleString('en-IN')],
          ['Rescued', summary.rescued_percent === null ? 'No data' : `${summary.rescued_percent}%`],
          ['Median time to rescue', summary.median_minutes_to_rescue === null ? 'No data' : duration(summary.median_minutes_to_rescue)],
          ['Call cost per rescue', summary.call_cost_per_rescue_paise === null ? 'No data' : `₹${(summary.call_cost_per_rescue_paise / 100).toFixed(2)}`],
        ].map(([label, value]) => <article key={label}><span>{label}</span><strong>{value}</strong></article>)}
      </section>}
      {page === 'Overview' && summary && <div className="ops-insights">
        <section className="ops-panel ops-chart"><h2>Verified courier updates</h2><p>Last 7 days · UTC</p>
          <div className="ops-bars" aria-label="Daily verified courier updates">{summary.trend.map(day =>
            <div key={day.day}><span>{day.count}</span><i style={{ height: `${4 + day.count * 76 / Math.max(1, ...summary.trend.map(row => row.count))}px` }} />
              <small>{day.day.slice(5)}</small></div>)}</div>
        </section>
        <section className="ops-panel ops-chart"><h2>Top delivery exceptions</h2>
          <dl>{Object.entries(summary.reasons).sort((a,b) => b[1]-a[1]).slice(0,5).map(([label, count]) =>
            <div key={label}><dt>{text(label)}</dt><dd>{count}</dd></div>)}</dl>
          {!Object.keys(summary.reasons).length && <p>No exceptions recorded.</p>}
        </section>
      </div>}
      {page === 'Integration health' && health && <section className="ops-panel ops-health"><h2>Dellivery TMS <Badge value={health.status} /></h2>
        <dl>{Object.entries({ 'Workspace ID': tenant, 'Last completed scan': health.last_completed_scan_at ? date(health.last_completed_scan_at) : 'No completed scan',
          'Next page': health.next_page ?? '—', 'Requests': health.metrics?.requests ?? '—',
          'Rate limits': health.metrics?.rate_limited ?? '—', 'Retries': health.metrics?.retries ?? '—',
          'Uncertain writes': health.uncertain_writes, 'Reconciled operations': health.reconciled_operations,
          ...(capabilities ? { 'AI clarification': capabilities.ai_clarification_configured ? 'Configured' : 'Disabled',
            'AI last observed': capabilities.observations.ai_clarification ? text(capabilities.observations.ai_clarification.status) + ' · ' + date(capabilities.observations.ai_clarification.observed_at) : 'Not observed',
            'Job runner last seen': capabilities.observations.job_runner ? text(capabilities.observations.job_runner.status) + ' · ' + date(capabilities.observations.job_runner.observed_at) : 'Not observed',
            'Customer messaging': text(capabilities.messaging_channel), 'Outreach': text(capabilities.outreach_mode) } : {})
        }).map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
      </section>}
      {page === 'Integration health' && capabilities?.voice_simulator_enabled && <section className="ops-panel ops-health">
        <h2>Voice simulator</h2>
        {voiceCalls.length ? <ul>{voiceCalls.map(call => <li key={call.id}>
          {text(call.status)} · Scheduled {date(call.scheduled_at)}
          {call.answered_at && ` · Answered ${date(call.answered_at)}`}
          {call.ended_at && ` · Ended ${date(call.ended_at)}`}
        </li>)}</ul> : <p>No simulated calls recorded.</p>}
      </section>}
      {page === 'Voice calls' && tenant && <VoicePage key={tenant} api={api} base={base} refresh={refresh}
        admin={identity?.memberships.find(m => m.tenant_id === tenant)?.role === 'admin'} />}
      {page !== 'Integration health' && page !== 'Voice calls' && tenant && <div className={'ops-grid' + (selection ? ' with-detail' : '')}>
        <section className="ops-panel ops-queue"><div className="ops-panel-header"><h2>{page === 'Overview' ? 'Recent exceptions' : page}</h2>
          <span>{total.toLocaleString('en-IN')} events</span></div>
          <div className="ops-filters"><label><span>Search AWB</span><input value={search} placeholder="Enter an AWB" onChange={e => {setSearch(e.target.value);setOffset(0)}} /></label>
            <label><span>Recovery state</span><select value={state} onChange={e => {setState(e.target.value);setOffset(0)}}>
              <option value="">All states</option>{['NEW','CONTACTED','COLLECTING','AWAITING_CONFIRMATION','RESOLVED','NEEDS_REVIEW','HUMAN_OWNED','OPTED_OUT'].map(item =>
                <option value={item} key={item}>{text(item)}</option>)}</select></label>
            <label><span>NDR reason</span><select value={reason} onChange={e => {setReason(e.target.value);setOffset(0)}}>
              <option value="">All reasons</option>{Object.keys(summary?.reasons ?? {}).sort().map(item =>
                <option key={item} value={item}>{text(item)}</option>)}</select></label></div>
          <details><summary>More filters</summary><div className="ops-filters">
            {(['brand', 'from_date', 'to_date'] as const).map((key) =>
              <label key={key}>{({brand: 'Brand', from_date: 'From date (IST)', to_date: 'Through date (IST)'})[key]}
                <input type={key === 'brand' ? 'text' : 'date'} value={filters[key]} onChange={e => {
                  setFilters({ ...filters, [key]: e.target.value }); setOffset(0)
                }} /></label>)}
            {(['owner', 'channel', 'language'] as const).map(key => <label key={key}>{text(key)}
              <select value={filters[key]} onChange={e => {setFilters({ ...filters, [key]: e.target.value });setOffset(0)}}>
                <option value="">All</option>{(key === 'owner' ? ['AI','HUMAN','unassigned'] : key === 'language' ? ['en','hi','hinglish','ta']
                  : ['chat','voice','simulator','evaluator']).map(value =>
                  <option key={value} value={value}>{({ en: 'English', hi: 'Hindi', ta: 'Tamil' } as Record<string, string>)[value] ?? text(value)}</option>)}</select></label>)}
          </div></details>
          <div className="ops-table"><table><thead><tr><th>Shipment AWB</th><th>NDR reason</th><th>Recovery state</th><th>Attempted (IST)</th></tr></thead>
            <tbody>{visible.map(row => <tr key={row.event_id} className={selection?.event_id === row.event_id ? 'is-selected' : ''}>
              <td><button className="ops-link" onClick={e => open(row, e.currentTarget)}>{row.awb}</button><small>{row.brand ?? '—'}</small></td>
              <td>{text(row.reason)}</td><td><Badge value={row.state} /></td><td>{date(row.occurred_at)}</td>
            </tr>)}</tbody></table></div>
          {visible.length === 0 && <p className="ops-empty" role="status">{loading ? 'Loading delivery exceptions…' : 'No records match this view.'}</p>}
          {page !== 'Overview' && <div className="ops-pagination"><span>{total ? `${offset + 1}–${Math.min(offset + 25, total)} of ${total}` : '0 results'}</span>
            <select aria-label="Sort by attempt date" value={sort} onChange={e => {setSort(e.target.value); setOffset(0)}}>
              <option value="newest">Newest first</option><option value="oldest">Oldest first</option>
            </select>
            <button className="ops-secondary" disabled={offset === 0 || loading} onClick={() => setOffset(offset - 25)}>Previous</button>
            <button className="ops-secondary" disabled={offset + 25 >= total || loading} onClick={() => setOffset(offset + 25)}>Next</button></div>}
        </section>
        {selection && <section className="ops-panel ops-detail" aria-label="Shipment details">
          <div className="ops-panel-header"><div><small>Shipment</small><h2 ref={detailHeading} tabIndex={-1}>{selection.awb}</h2></div>
            <button className="ops-secondary" onClick={() => {open(); queueTrigger.current?.focus()}}>Close</button></div>
          {detailError && <p className="ops-alert" role="alert">{detailError}</p>}
          {!selected && !detailError && <p className="ops-empty" role="status">Loading shipment…</p>}
          {selected && <div className="ops-detail-body">
            <div className="ops-badges"><Badge value={selected.state} />{selected.owner && <Badge value={selected.owner} />}</div>
            <dl><div><dt>Exception</dt><dd>{text(selected.reason)}</dd></div><div><dt>Payment</dt><dd>{selected.payment_mode ?? 'Unknown'}</dd></div></dl>
            <h3>Recovery action</h3>
            {selected.proposal ? <p>{text(selected.proposal.action)} · {text(selected.proposal.confirmation)}<br />
              {selected.proposal.operation ? <Badge value={selected.proposal.operation} /> : 'No courier update recorded'}</p> : <p>No active recovery proposal.</p>}
            {selected.proposal?.action === 'reattempt' && selected.proposal.confirmation === 'confirmed' && selected.owner === 'AI' && !selected.opted_out &&
              !['verified','observed_match','rejected'].includes(selected.proposal.operation || '') &&
              <button className="ops-primary" disabled={busy} onClick={() => perform(
                '/tms/reattempts/' + selected.proposal!.id + (selected.proposal!.operation === 'uncertain' ? '?reconcile=true' : ''),
                undefined, data => setNotice('Courier operation: ' + text(data.status || 'unknown')))}>
                {selected.proposal.operation === 'uncertain' ? 'Check courier state' : 'Apply confirmed reattempt'}</button>}
            {!selected.opted_out && (!selected.proposal || selected.proposal.confirmation !== 'confirmed') && ['NEW','CONTACTED','COLLECTING','AWAITING_CONFIRMATION'].includes(selected.state) &&
              <form className="ops-propose" onSubmit={e => { e.preventDefault(); perform('/recovery/' + selected.event_id + '/reattempt', { date: attemptDate, slot }, data => {
                if (data.chat_path?.startsWith('/recovery?')) setLink(data.chat_path)
              }) }}>
                <label>Reattempt date<input required type="date" value={attemptDate} onChange={e => setAttemptDate(e.target.value)} /></label>
                <label>Slot<select value={slot} onChange={e => setSlot(e.target.value)}>{['morning','afternoon','evening'].map(value => <option key={value} value={value}>{text(value)}</option>)}</select></label>
                <button className="ops-primary" disabled={busy}>Create proposal</button>
              </form>}
            {link && !selected.opted_out && <p><a href={link} target="_blank" rel="noreferrer">Open customer recovery link ↗</a></p>}
            {selected.conversation_id && <VoiceEligibility key={selected.conversation_id} api={api} base={base} refresh={refresh}
              conversation={selected.conversation_id} admin={identity?.memberships.find(m => m.tenant_id === tenant)?.role === 'admin'} />}
            <h3>Conversation</h3>
            {selected.conversation_id && !selected.opted_out && ['NEW','CONTACTED','COLLECTING','AWAITING_CONFIRMATION','NEEDS_REVIEW','HUMAN_OWNED'].includes(selected.state) &&
              <button className="ops-secondary" disabled={busy} onClick={() => perform(
                '/conversations/' + selected.conversation_id + '/ownership/' + (selected.owner === 'HUMAN' ? 'release' : 'takeover'))}>
                {selected.owner === 'HUMAN' ? 'Release to automation' : 'Take over'}</button>}
            <ul className="ops-thread">{selected.messages.map(item => <li key={item.id}><small>{text(item.actor)} · {date(item.at)}</small><p>{item.text}</p></li>)}</ul>
            {messageOffset > 0 && <button className="ops-secondary" onClick={() => setMessageOffset(Math.max(0, messageOffset - 50))}>Newer messages</button>}
            {'has_older_messages' in selected && Boolean(selected.has_older_messages) &&
              <button className="ops-secondary" onClick={() => setMessageOffset(messageOffset + 50)}>Older messages</button>}
            {!selected.messages.length && <p>No conversation messages yet.</p>}
            {selected.owner === 'HUMAN' && !selected.opted_out && <form onSubmit={event => {
              event.preventDefault(); perform('/operations/conversations/' + selected.conversation_id + '/messages',
                { text: message }, () => setMessage(''))
            }}><label>Reply to customer<textarea required maxLength={2000} value={message} onChange={e => setMessage(e.target.value)} /></label>
              <button className="ops-primary" disabled={busy || !message.trim()}>Send to web chat</button></form>}
            {notice && <p role="status">{notice}</p>}
            <h3>Shipment timeline</h3>
            {timeline.length ? <ol className="ops-timeline">{timeline.map((event, i) => <li key={event.at + i}>
              <strong>{text(event.type)}{event.data.status ? ' · ' + text(event.data.status) : ''}</strong><small>{date(event.at)}</small></li>)}</ol>
              : <p>No timeline events recorded.</p>}
          </div>}
        </section>}
      </div>}
    </main>
  </div>
}

export function Badge({ value }: { value: string }) {
  return <span className="ops-badge" data-state={value}>{text(value)}</span>
}
