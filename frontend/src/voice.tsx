import React, { useEffect, useState } from 'react'
import { Badge, date, text } from './operations'

type Api = <T>(path: string, options?: RequestInit) => Promise<T>
type Status = {
  provider: string; test_mode: boolean; blockers: string[]; paused: boolean; pause_reason: string
  recorded_balance_paise: number | null; balance_observed_at: string | null; committed_since_balance_paise: number
  spent_total_paise: number; spent_today_paise: number; total_budget_paise: number; daily_budget_paise: number
  renewal_reserve_paise: number; maximum_call_paise: number; maximum_call_seconds: number; renewal_at: string | null
  renewal_warning: boolean; confirmation_evidence: string; recipients: { label: string; masked: string }[]
  last_synced_at: string | null
}
type Call = {
  id: string; conversation_id: string; mode: string; status: string; provider: string; provider_call_id: string | null
  attempt_number: number; recipient_masked: string | null; scheduled_at: string; dispatched_at: string | null
  answered_at: string | null; ended_at: string | null; consented_at: string | null; blockers: string[]
  outcome: string | null; failure: string | null; language: string | null; duration_ms: number | null
  reserved_paise: number; settled_paise: number | null; synced_at: string | null
  events?: { kind: string; at: string }[]
}
type Eligibility = { eligible: boolean; blockers: string[]; earliest_at: string | null }
type Props = { api: Api; base: string; admin: boolean; refresh: number }

const reasons: Record<string, string> = {
  voice_disabled: 'Voice calling is turned off', provider_disabled: 'No voice provider is selected',
  provider_unconfigured: 'Sarvam settings are incomplete', entitlement_unverified: 'Sarvam calling access is not confirmed',
  tenant_not_authorized: 'This workspace is not approved for calling', courier_unconfigured: 'The courier connection is not set up',
  customer_calling_unsupported: 'Only approved test phones can be called', paused: 'Calling is paused',
  balance_unknown: 'No credit balance has been recorded', balance_stale: 'The recorded credit balance is out of date',
  insufficient_balance: 'Not enough credit for one call', renewal_reserve: 'The remaining credit is kept for number renewal',
  renewal_unconfirmed: 'The number renewal date is missing or has passed', total_budget: 'The total budget would be exceeded',
  daily_budget: 'Today’s budget would be exceeded', recipient_not_approved: 'Choose an approved test phone',
  human_takeover: 'A team member owns this conversation', conversation_state: 'The conversation is not waiting for the customer',
  ndr_not_active: 'The delivery issue is closed', opted_out: 'The customer opted out', brand_disallows_voice: 'The brand has not allowed calls',
  customer_replied: 'The customer already replied', outreach_missing: 'No first message was recorded',
  reminder_missing: 'No reminder was recorded', call_already_open: 'A call is already open',
  attempt_limit: 'The call limit for this delivery is used', concurrency_limit: 'Another call is in progress',
}
const explain = (reason: string) => reasons[reason] ?? text(reason)
const rupees = (paise: number | null) => paise === null ? 'Not recorded' : '₹' + (paise / 100).toFixed(2)
const when = (value: string | null) => value ? date(value) : '—'
const post = (body?: object): RequestInit => ({ method: 'POST', body: body ? JSON.stringify(body) : undefined })

function Blockers({ items }: { items: string[] }) {
  return <ul className="ops-blockers">{[...new Set(items)].map(item => <li key={item}>{explain(item)}</li>)}</ul>
}

function useAction(reload: () => void) {
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  async function run(action: () => Promise<unknown>, done: string) {
    setBusy(true); setNotice('')
    try { await action(); setNotice(done) } catch (failure) { setNotice((failure as Error).message) }
    finally { setBusy(false); reload() }
  }
  return { busy, notice, run }
}

export function VoicePage({ api, base, admin, refresh }: Props) {
  const [status, setStatus] = useState<Status>()
  const [calls, setCalls] = useState<Call[]>()
  const [open, setOpen] = useState<string>()
  const [detail, setDetail] = useState<Call>()
  const [error, setError] = useState('')
  const [version, setVersion] = useState(0)
  const [balance, setBalance] = useState('')
  const [renewal, setRenewal] = useState('')
  const { busy, notice, run } = useAction(() => setVersion(value => value + 1))

  useEffect(() => {
    let active = true
    const load = () => Promise.all([api<Status>(base + '/voice/status'), api<Call[]>(base + '/voice/calls'),
      open ? api<Call>(base + '/voice/calls/' + open) : Promise.resolve(undefined)]).then(([state, rows, one]) => {
      if (active) { setStatus(state); setCalls(rows); setDetail(one); setError('') }
    }).catch(failure => { if (active) setError(failure.message) })
    load()
    const timer = window.setInterval(load, 15000)
    return () => { active = false; clearInterval(timer) }
  }, [base, refresh, version, open])

  const act = (path: string, body: object | undefined, done: string) => run(() => api(base + '/voice' + path, post(body)), done)
  const paise = /^\d{1,6}(\.\d{1,2})?$/.test(balance) ? Math.round(Number(balance) * 100) : null
  if (!status || !calls) return error ? <p role="alert" className="ops-alert">{error}</p>
    : <p role="status" className="ops-panel">Loading voice records…</p>
  return <>
    {error && <p role="alert" className="ops-alert">{error} The records below may be out of date.</p>}
    {notice && <p role="status" className="ops-panel">{notice}</p>}
    <section className="ops-panel ops-health"><h2>Genuine calling <Badge value={status.blockers.length ? 'unavailable' : 'ready'} /></h2>
      {status.blockers.length > 0 && <><p>No call can be placed until these are resolved:</p><Blockers items={status.blockers} /></>}
      {status.renewal_warning && status.provider === 'sarvam' && <p className="ops-alert">Check the number renewal. If credit runs short on the renewal date, Sarvam releases the number.</p>}
      <dl>{Object.entries({
        'Provider': status.provider === 'sarvam' ? 'Sarvam Voice Agents' : 'Disabled',
        'Recipients': status.recipients.length ? status.recipients.map(item => `${item.label} (${item.masked})`).join(', ') : 'No approved test phone',
        'Balance you recorded': rupees(status.recorded_balance_paise), 'Balance recorded at': when(status.balance_observed_at),
        'Reserved or used since then': rupees(status.committed_since_balance_paise),
        'Kept for number renewal': rupees(status.renewal_reserve_paise), 'Number renews': when(status.renewal_at),
        'Used today': `${rupees(status.spent_today_paise)} of ${rupees(status.daily_budget_paise)}`,
        'Used in total': `${rupees(status.spent_total_paise)} of ${rupees(status.total_budget_paise)}`,
        'Reserved per call': `${rupees(status.maximum_call_paise)} for up to ${status.maximum_call_seconds} seconds`,
        'Spoken confirmation': status.confirmation_evidence === 'transcript' ? 'Can update the courier' : 'Goes to a person for review',
        'Last provider check': when(status.last_synced_at),
      }).map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
      {admin ? <div className="ops-voice-controls">
        <button className={status.paused ? 'ops-secondary' : 'ops-danger'} disabled={busy}
          onClick={() => act('/control', { paused: !status.paused }, status.paused ? 'Calling is allowed again.' : 'Calling is paused.')}>
          {status.paused ? 'Allow calling' : 'Stop all calling'}</button>
        <form onSubmit={event => { event.preventDefault(); if (paise !== null) act('/control',
          { balance_paise: paise, ...(renewal ? { renewal_at: renewal + 'T00:00:00+05:30' } : {}) }, 'Credit details recorded.') }}>
          <label>Credits left in Sarvam (₹)<input required inputMode="decimal" value={balance} aria-invalid={balance !== '' && paise === null}
            onChange={event => setBalance(event.target.value)} /></label>
          <label>Number renewal date<input type="date" value={renewal} onChange={event => setRenewal(event.target.value)} /></label>
          <button className="ops-secondary" disabled={busy || paise === null}>Record</button>
        </form></div> : <p>Only an administrator can change calling controls.</p>}
    </section>
    <section className="ops-panel ops-health"><h2>Genuine calls</h2>
      {!calls.length ? <p>No genuine calls recorded. Simulated calls are listed under Integration health.</p> :
        <div className="ops-table"><table><thead><tr><th>Scheduled (IST)</th><th>Status</th><th>Phone</th><th>Outcome</th><th>Cost</th></tr></thead>
          <tbody>{calls.map(call => <tr key={call.id} className={open === call.id ? 'is-selected' : ''}>
            <td><button className="ops-link" aria-expanded={open === call.id} onClick={() => { setDetail(undefined); setOpen(open === call.id ? undefined : call.id) }}>{date(call.scheduled_at)}</button></td>
            <td><Badge value={call.status} /></td><td>{call.recipient_masked ?? '—'}</td>
            <td>{call.outcome ? text(call.outcome) : '—'}</td>
            <td>{call.settled_paise !== null ? rupees(call.settled_paise) : call.reserved_paise ? rupees(call.reserved_paise) + ' reserved' : '—'}</td>
          </tr>)}</tbody></table></div>}
      {open && !detail && !error && <p role="status">Loading call…</p>}
      {detail && <div className="ops-detail-body" aria-label="Call details"><h3>Call details</h3>
        {detail.blockers.length > 0 && <Blockers items={detail.blockers} />}
        <dl>{Object.entries({
          'Provider call ID': detail.provider_call_id ?? 'Not received', 'Language': detail.language ?? '—',
          'Dispatched': when(detail.dispatched_at), 'Answered': when(detail.answered_at), 'Agreed to talk': when(detail.consented_at),
          'Ended': when(detail.ended_at), 'Provider duration': detail.duration_ms === null ? 'Not reported' : (detail.duration_ms / 1000).toFixed(1) + ' seconds',
          'Reserved': rupees(detail.reserved_paise), 'Cost from provider duration': detail.settled_paise === null ? 'Not settled' : rupees(detail.settled_paise),
          'Problem': detail.failure ? text(detail.failure) : 'None', 'Last provider check': when(detail.synced_at),
        }).map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
        {admin && detail.status === 'scheduled' && <button className="ops-secondary" disabled={busy}
          onClick={() => act(`/calls/${detail.id}/cancel`, undefined, 'The call was cancelled.')}>Cancel call</button>}
        {admin && ['dispatch_uncertain', 'reconciliation_required', 'accepted', 'ending'].includes(detail.status) && <button className="ops-secondary" disabled={busy}
          onClick={() => act(`/calls/${detail.id}/review`, { action: 'recheck' }, 'Another provider check is queued.')}>Check with Sarvam again</button>}
        {admin && detail.status === 'reconciliation_required' && <button className="ops-secondary" disabled={busy}
          onClick={() => act(`/calls/${detail.id}/review`, { action: 'close_at_maximum_charge' }, 'The call was closed at its full reserved cost.')}>Close at full reserved cost</button>}
        <p><small>Sarvam offers no way to hang up a call from here. Stopping calls or taking over blocks every further action on the line.</small></p>
        <ol className="ops-timeline">{(detail.events ?? []).map((event, index) => <li key={index}><strong>{text(event.kind)}</strong><small>{date(event.at)}</small></li>)}</ol>
      </div>}
    </section>
  </>
}

export function VoiceEligibility({ api, base, admin, refresh, conversation }: Props & { conversation: string }) {
  const [status, setStatus] = useState<Status>()
  const [recipient, setRecipient] = useState('')
  const [result, setResult] = useState<Eligibility>()
  const [error, setError] = useState('')
  const [version, setVersion] = useState(0)
  const { busy, notice, run } = useAction(() => setVersion(value => value + 1))

  useEffect(() => {
    let active = true
    api<Status>(base + '/voice/status').then(async state => {
      if (!active) return
      setStatus(state)
      if (state.provider !== 'sarvam') return
      const label = recipient || state.recipients[0]?.label || ''
      const value = await api<Eligibility>(base + '/voice/eligibility/' + conversation + '?recipient=' + encodeURIComponent(label))
      if (active) { setRecipient(label); setResult(value); setError('') }
    }).catch(failure => { if (active) setError(failure.message) })
    return () => { active = false }
  }, [base, conversation, recipient, refresh, version])

  if (status && status.provider !== 'sarvam') return null
  return <><h3>Voice call</h3>
    {error && <p role="alert" className="ops-alert">{error}</p>}
    {!result && !error && <p role="status">Checking call eligibility…</p>}
    {result && !result.eligible && <><p>This delivery can’t be called now:</p><Blockers items={result.blockers} /></>}
    {result?.eligible && status && <>
      <p>Eligible from {when(result.earliest_at)}. Up to {rupees(status.maximum_call_paise)} is reserved for the call.</p>
      {admin ? <form className="ops-propose" onSubmit={event => { event.preventDefault()
        run(() => api(base + '/voice/calls', post({ conversation_id: conversation, recipient })), 'The test call is scheduled.') }}>
        <label>Approved test phone<select value={recipient} onChange={event => setRecipient(event.target.value)}>
          {status.recipients.map(item => <option key={item.label} value={item.label}>{item.label} ({item.masked})</option>)}</select></label>
        <button className="ops-primary" disabled={busy}>Schedule test call</button></form>
        : <p>Only an administrator can schedule a call.</p>}</>}
    {notice && <p role="status">{notice}</p>}
  </>
}
