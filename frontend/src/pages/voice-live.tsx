import { Check, CircleHelp, X } from 'lucide-react'
import React, { useEffect, useState } from 'react'
import { refreshAll, request, useQuery } from '../lib/api'
import { at, duration, label, paise } from '../lib/format'
import { Link } from '../lib/router'
import { Card, ConfirmationDialog, EmptyState, ErrorState, LoadingSkeleton, Notice, StatusBadge, useAction } from '../ui/kit'
import { TestParcelForm } from '../ui/webtest'
import { useWorkspace } from './shell'

type Status = {
  provider: string; test_mode: boolean; blockers: string[]; paused: boolean; pause_reason: string
  recorded_balance_paise: number | null; balance_observed_at: string | null; committed_since_balance_paise: number
  spent_total_paise: number; spent_today_paise: number; total_budget_paise: number; daily_budget_paise: number
  renewal_reserve_paise: number; maximum_call_paise: number; maximum_call_seconds: number; renewal_at: string | null
  renewal_warning: boolean; confirmation_evidence: string; recipients: { label: string; masked: string }[]; last_synced_at: string | null
}
type Call = {
  id: string; conversation_id: string; status: string; provider_call_id: string | null; recipient_masked: string | null; scheduled_at: string
  dispatched_at: string | null; answered_at: string | null; ended_at: string | null; consented_at: string | null; blockers: string[]; outcome: string | null
  failure: string | null; language: string | null; duration_ms: number | null; reserved_paise: number; settled_paise: number | null; synced_at: string | null; events?: { kind: string; at: string }[]
}
type Eligibility = { eligible: boolean; blockers: string[]; earliest_at: string | null }

const reasons: Record<string, string> = {
  voice_disabled: 'Voice calling is turned off', provider_disabled: 'No voice provider is selected', provider_unconfigured: 'Sarvam settings are incomplete',
  entitlement_unverified: 'Sarvam calling access is not confirmed', tenant_not_authorized: 'This workspace is not approved for calling', courier_unconfigured: 'The courier connection is not set up',
  customer_calling_unsupported: 'Only approved test phones can be called', paused: 'Calling is paused', balance_unknown: 'No credit balance has been recorded', balance_stale: 'The recorded credit balance is out of date',
  insufficient_balance: 'Not enough credit for one call', renewal_reserve: 'The remaining credit is kept for number renewal', renewal_unconfirmed: 'The number renewal date is missing or has passed',
  total_budget: 'The total budget would be exceeded', daily_budget: 'Today’s budget would be exceeded', recipient_not_approved: 'Choose an approved test phone', human_takeover: 'A team member owns this conversation',
  conversation_state: 'The conversation is not waiting for the customer', ndr_not_active: 'The delivery issue is closed', opted_out: 'The customer opted out', brand_disallows_voice: 'The brand has not allowed calls',
  customer_replied: 'The customer already replied', outreach_missing: 'No first message was recorded', reminder_missing: 'No reminder was recorded', call_already_open: 'A call is already open',
  attempt_limit: 'The call limit for this delivery is used', concurrency_limit: 'Another call is in progress',
}
const explain = (reason: string) => reasons[reason] ?? label(reason)
const when = (value: string | null) => value ? at(value) : 'Not recorded'
const Blockers = ({ items }: { items: string[] }) => <ul className="checks">{[...new Set(items)].map(item => <li key={item}><X size={15} className="bad" aria-hidden />{explain(item)}</li>)}</ul>

function readiness(status: Status): [string, boolean | null, string?][] {
  const has = (...keys: string[]) => keys.some(key => status.blockers.includes(key))
  return [
    ['Voice turned on', !has('voice_disabled')], ['Provider selected', !has('provider_disabled')], ['Sarvam settings complete', !has('provider_unconfigured')],
    ['Outbound access confirmed by the owner', !has('entitlement_unverified')], ['Workspace approved for calling', !has('tenant_not_authorized')], ['Courier connected', !has('courier_unconfigured')],
    ['Approved test phone', status.recipients.length > 0], ['Calling allowed', !status.paused],
    // The server checks credit only when calling is not paused.
    ['Credit and budget cover one call', status.paused ? null : !has('balance_unknown', 'balance_stale', 'insufficient_balance', 'renewal_reserve', 'total_budget', 'daily_budget'), 'Checked once calling is allowed'],
    ['Number renewal date recorded', status.paused ? null : !has('renewal_unconfirmed'), 'Checked once calling is allowed'],
  ]
}

function Credit({ status }: { status: Status }) {
  const balance = status.recorded_balance_paise
  const committed = status.committed_since_balance_paise, reserve = status.renewal_reserve_paise
  const free = balance === null ? null : Math.max(0, balance - committed - reserve)
  const kept = balance === null ? 0 : Math.min(reserve, Math.max(0, balance - committed))
  return <Card title="Credit" description="You enter the balance by hand. Sarvam does not report it to Artioq.">
    {balance !== null && balance > 0 && <><div className="meter" role="img" aria-label={`Used ${paise(committed)}, kept for renewal ${paise(kept)}, available ${paise(free)}`}>
      {[[Math.min(committed, balance), 'var(--chart-3)'], [kept, 'var(--chart-2)'], [free ?? 0, 'var(--chart-1)']].map(([value, color], index) => Number(value) > 0 && <span key={index} style={{ flexGrow: Number(value), background: String(color) }} />)}</div></>}
    <dl className="facts"><div><dt>Last recorded balance</dt><dd className="num">{paise(balance)}</dd></div><div><dt>Recorded at</dt><dd>{when(status.balance_observed_at)}</dd></div>
      <div><dt><Key color="var(--chart-1)" />Available for calls</dt><dd className="num">{paise(free)}</dd></div><div><dt><Key color="var(--chart-2)" />Kept for number renewal</dt><dd className="num">{paise(reserve)}</dd></div><div><dt><Key color="var(--chart-3)" />Reserved or used since then</dt><dd className="num">{paise(committed)}</dd></div>
      <div><dt>Used today</dt><dd className="num">{paise(status.spent_today_paise)} of {paise(status.daily_budget_paise)}</dd></div><div><dt>Used in total</dt><dd className="num">{paise(status.spent_total_paise)} of {paise(status.total_budget_paise)}</dd></div>
      <div><dt>Reserved for each call</dt><dd className="num">{paise(status.maximum_call_paise)}, up to {status.maximum_call_seconds} s</dd></div><div><dt>Number renews</dt><dd>{when(status.renewal_at)}</dd></div></dl></Card>
}
const Key = ({ color }: { color: string }) => <i aria-hidden style={{ display: 'inline-block', width: 9, height: 9, borderRadius: 3, background: color, marginRight: 8 }} />

export function LiveVoice() {
  const { base, role } = useWorkspace()
  const admin = role === 'admin'
  const status = useQuery<Status>(base + '/voice/status', { poll: 20_000 })
  const calls = useQuery<Call[]>(base + '/voice/calls', { poll: 20_000 })
  const [open, setOpen] = useState<string | null>(null)
  const detail = useQuery<Call>(open && `${base}/voice/calls/${open}`, { poll: 20_000 })
  const [balance, setBalance] = useState('')
  const [renewal, setRenewal] = useState('')
  const [allowing, setAllowing] = useState(false)
  const { busy, run } = useAction()
  const data = status.data
  const amount = /^\d{1,6}(\.\d{1,2})?$/.test(balance) ? Math.round(Number(balance) * 100) : null
  const act = (path: string, body: object | undefined, done: string) => run(async () => { await request(`${base}/voice${path}`, { method: 'POST', body }); setAllowing(false); refreshAll() }, done)
  if (!data) return status.error ? <Card><ErrorState error={status.error} retry={status.reload} /></Card> : <LoadingSkeleton rows={3} height={130} text="Loading voice records" />
  const call = detail.data
  return <>
    <Card title={<span className="row">Genuine calling <StatusBadge value={data.blockers.length ? 'blocked' : 'healthy'}>{data.blockers.length ? 'Blocked' : 'Ready'}</StatusBadge></span>} description={data.provider === 'sarvam' ? 'Provider: Sarvam Voice Agents' : 'Provider: none selected'}
      actions={admin && <button className={'button compact ' + (data.paused ? '' : 'danger')} disabled={busy} onClick={() => data.paused ? setAllowing(true) : act('/control', { paused: true }, 'Calling is paused.')}>{data.paused ? 'Allow calling' : 'Stop all calling'}</button>}>
      <ul className="readiness">{readiness(data).map(([name, passed, note]) => <li key={name}>{passed === null ? <CircleHelp size={15} className="muted" aria-hidden /> : passed ? <Check size={15} className="good" aria-hidden /> : <X size={15} className="bad" aria-hidden />}<span>{name}<span className="sr-only">: {passed === null ? 'not checked' : passed ? 'yes' : 'no'}</span>{passed === null && <><br /><small className="muted">{note}</small></>}</span></li>)}</ul>
      <div className="stack-small" style={{ marginTop: 16 }}>{data.renewal_warning && data.provider === 'sarvam' && <Notice tone="warn">Check the number renewal. If credit runs short on that date, Sarvam releases the number.</Notice>}
        <Notice>{data.confirmation_evidence === 'transcript' ? 'A spoken yes with transcript evidence can update the courier.' : 'A spoken yes always goes to a person for review. It never updates the courier by itself.'}</Notice>
        <p className="small muted">Approved phones: {data.recipients.length ? data.recipients.map(item => `${item.label} (${item.masked})`).join(', ') : 'none'}. Last provider check: {when(data.last_synced_at).toLowerCase()}.</p></div>
      <ConfirmationDialog open={allowing} title="Allow genuine calls?" confirm="Allow calling" busy={busy} onClose={() => setAllowing(false)} onConfirm={() => act('/control', { paused: false }, 'Calling is allowed.')}>Calls to approved test phones can then use Sarvam credit. Every other check still applies.</ConfirmationDialog></Card>
    <div className="grid"><div className="five"><Credit status={data} /></div>
      <Card className="seven" title="Update credit details" description={admin ? 'Copy the figures from the Sarvam dashboard.' : undefined}>{admin ? <form className="row" style={{ alignItems: 'flex-end' }} onSubmit={event => { event.preventDefault(); if (amount !== null) act('/control', { balance_paise: amount, ...(renewal ? { renewal_at: renewal + 'T00:00:00+05:30' } : {}) }, 'Credit details recorded.') }}>
        <label className="field">Credits left (₹)<input required inputMode="decimal" value={balance} aria-invalid={balance !== '' && amount === null} onChange={event => setBalance(event.target.value)} /></label><label className="field">Number renewal date<input type="date" value={renewal} onChange={event => setRenewal(event.target.value)} /></label><button className="button" disabled={busy || amount === null}>Record</button></form> : <p className="muted">Only an administrator can change calling controls.</p>}</Card></div>
    {admin && <VoiceTests status={data} open={setOpen} />}
    <Card title="Genuine calls" description="Calls placed through the provider. Simulations are never listed here." flush>{calls.data?.length ? <div className="table-scroll"><table className="table clickable"><thead><tr><th>Scheduled (IST)</th><th>Status</th><th>Phone</th><th>Language</th><th>Duration</th><th>Outcome</th><th className="right">Cost</th></tr></thead><tbody>{calls.data.map(item => <tr key={item.id} aria-selected={open === item.id} onClick={() => setOpen(open === item.id ? null : item.id)}>
        <td><button className="text-button" aria-expanded={open === item.id}>{at(item.scheduled_at)}</button></td><td><StatusBadge value={item.status} /></td><td className="num">{item.recipient_masked ?? '—'}</td><td>{label(item.language)}</td><td className="num">{item.duration_ms === null ? 'Not reported' : `${(item.duration_ms / 1000).toFixed(0)} s`}</td><td>{label(item.outcome)}</td><td className="right num">{item.settled_paise !== null ? paise(item.settled_paise) : item.reserved_paise ? `${paise(item.reserved_paise)} reserved` : '—'}</td></tr>)}</tbody></table></div>
      : calls.error ? <ErrorState error={calls.error} retry={calls.reload} /> : <EmptyState title="No genuine call has been placed">{calls.data ? 'Calls appear here only after the owner finishes setup and approves one.' : 'Loading'}</EmptyState>}
      {open && call && <div className="card-body stack"><h3>Call details</h3>{call.blockers.length > 0 && <Blockers items={call.blockers} />}
        <dl className="facts">{Object.entries({ 'Provider call ID': call.provider_call_id ?? 'Not received', Dispatched: when(call.dispatched_at), Answered: when(call.answered_at), 'Agreed to talk': when(call.consented_at), Ended: when(call.ended_at), Reserved: paise(call.reserved_paise), 'Cost from provider duration': call.settled_paise === null ? 'Not settled' : paise(call.settled_paise), Problem: call.failure ? label(call.failure) : 'None', 'Last provider check': when(call.synced_at) }).map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>
        {admin && <div className="row">{call.status === 'scheduled' && <button className="button compact" disabled={busy} onClick={() => act(`/calls/${call.id}/cancel`, undefined, 'The call was cancelled.')}>Cancel call</button>}
          {['dispatch_uncertain', 'reconciliation_required', 'accepted', 'ending'].includes(call.status) && <button className="button compact" disabled={busy} onClick={() => act(`/calls/${call.id}/review`, { action: 'recheck' }, 'Another provider check is queued.')}>Check with Sarvam again</button>}
          {call.status === 'reconciliation_required' && <button className="button compact" disabled={busy} onClick={() => act(`/calls/${call.id}/review`, { action: 'close_at_maximum_charge' }, 'The call was closed at its full reserved cost.')}>Close at full reserved cost</button>}</div>}
        <p className="small muted">Sarvam offers no way to hang up from here. Stopping calls or taking over blocks every further action on the line.</p>
        <ol className="feed">{(call.events ?? []).map((event, index) => <li key={index} style={{ gridTemplateColumns: '1fr auto' }}><span>{label(event.kind)}</span><small>{at(event.at)}</small></li>)}</ol></div>}</Card>
  </>
}

type VoiceTest = {
  awb: string; event_id: string; conversation_id: string; reason: string; language: string; created_at: string; reminder_due_at: string | null; reminder_recorded_at: string | null
  earliest_at: string | null; waiting: boolean; callable_now: boolean; blockers: string[]; call: { id: string; status: string } | null
}
type VoiceTestList = { recipient: { label: string; masked: string } | null; reserve_paise: number; window: [number, number]; tests: VoiceTest[] }
const hour = (value: number) => `${value % 12 || 12} ${value % 24 < 12 ? 'AM' : 'PM'}`

function VoiceTests({ status, open }: { status: Status; open: (call: string) => void }) {
  const { base } = useWorkspace()
  const { data, error, reload } = useQuery<VoiceTestList>(base + '/voice-tests', { poll: 20_000 })
  const { busy, run } = useAction()
  const [asking, setAsking] = useState<VoiceTest | null>(null)
  if (!data) return error ? <Card title="Sarvam voice test"><ErrorState error={error} retry={reload} /></Card> : null
  const phone = data.recipient, [start, end] = data.window
  const create = (body: object) => run(async () => { await request(base + '/voice-tests', { body }); refreshAll() }, 'Test parcel created. No call was scheduled.')
  const approve = () => run(async () => { const call = await request<Call>(base + '/voice/calls', { body: { conversation_id: asking!.conversation_id, recipient: phone!.label } }); setAsking(null); open(call.id); refreshAll() }, 'The test call is approved.')
  return <Card title={<span className="row">Sarvam voice test<StatusBadge value="sandbox" tone="good">Real Dellivery sandbox</StatusBadge></span>}
    description="Make a disposable parcel, wait for its reminder, then approve one genuine call. Creating a parcel never places or schedules a call, and no operational number counts it.">
    <div className="stack"><dl className="facts"><div><dt>Phone that will ring</dt><dd>{phone ? `${phone.label} (${phone.masked})` : 'Needs exactly one approved phone in VOICE_TEST_ALLOWLIST'}</dd></div><div><dt>Reserved for the call</dt><dd className="num">{paise(data.reserve_paise)}, up to {status.maximum_call_seconds} s</dd></div><div><dt>Calling hours</dt><dd>{hour(start)} to {hour(end)} IST</dd></div></dl>
      <TestParcelForm busy={busy} disabled={false} create={create} />
      {data.tests.map(test => <div className="start-link" key={test.conversation_id}><p><strong className="num">{test.awb}</strong> {label(test.reason)}, {label(test.language)}. Created {at(test.created_at)}.</p>
        {test.call ? <p className="row">Call record <StatusBadge value={test.call.status} /></p> : <>
          <p>{test.reminder_recorded_at ? `Reminder recorded ${at(test.reminder_recorded_at)}.` : test.reminder_due_at ? `Reminder due ${at(test.reminder_due_at)}. It is recorded on the next job run after that.` : 'No reminder is waiting.'}</p>
          {test.earliest_at && <p>{test.callable_now ? 'The waiting time is over and calling hours are open.' : <>Earliest call: <strong>{test.waiting ? 'about ' : ''}{at(test.earliest_at)} IST</strong>, in {duration(Math.max(1, (new Date(test.earliest_at).getTime() - Date.now()) / 60_000))}.</>}</p>}
          {test.blockers.length > 0 && <><p>Also needed before a call:</p><Blockers items={test.blockers} /></>}
          {test.blockers.includes('brand_disallows_voice') && <p><Link to="/app/brands">Open brand policies</Link> to allow voice calls for this parcel’s brand.</p>}</>}
        <div className="row">{test.call ? <button className="button" onClick={() => open(test.call!.id)}>Show call record</button> : <button className="button primary" disabled={busy || !test.callable_now || !phone} onClick={() => setAsking(test)}>Approve test call</button>}
          <Link className="button" to={'/app/conversations/' + test.event_id}>Conversation and timeline</Link></div></div>)}</div>
    <ConfirmationDialog open={Boolean(asking)} title="Place a genuine phone call?" confirm="Approve call" busy={busy} onClose={() => setAsking(null)} onConfirm={approve}>This rings {phone?.label} ({phone?.masked}) and can use up to {paise(data.reserve_paise)} of Sarvam credit. It is dialled on the next job run. If that run is after {hour(end)} IST, the call waits until {hour(start)} the next day unless you cancel it.</ConfirmationDialog></Card>
}

export function VoiceEligibility({ conversation, admin }: { conversation: string; admin: boolean }) {
  const { base } = useWorkspace()
  const { data: status } = useQuery<Status>(base + '/voice/status', { fresh: 30_000 })
  const [recipient, setRecipient] = useState('')
  useEffect(() => { if (!recipient && status?.recipients[0]) setRecipient(status.recipients[0].label) }, [status])
  const { data } = useQuery<Eligibility>(status?.provider === 'sarvam' ? `${base}/voice/eligibility/${conversation}?recipient=${encodeURIComponent(recipient)}` : null)
  const { busy, run } = useAction()
  const [asking, setAsking] = useState(false)
  if (status?.provider !== 'sarvam' || !data) return null
  const place = () => run(async () => { await request(base + '/voice/calls', { body: { conversation_id: conversation, recipient } }); setAsking(false); refreshAll() }, 'The test call is scheduled.')
  return <Card title="Voice call" level="h3">{!data.eligible ? <div className="stack-small"><p>This delivery can’t be called now:</p><Blockers items={data.blockers} /></div> : <div className="stack-small"><p>Eligible from {when(data.earliest_at)}. Up to {paise(status.maximum_call_paise)} is reserved for the call.</p>
    {admin ? <div className="row" style={{ alignItems: 'flex-end' }}><label className="field">Approved test phone<select value={recipient} onChange={event => setRecipient(event.target.value)}>{status.recipients.map(item => <option key={item.label} value={item.label}>{item.label} ({item.masked})</option>)}</select></label><button className="button" disabled={busy} onClick={() => setAsking(true)}>Schedule test call</button></div> : <p className="muted">Only an administrator can schedule a call.</p>}</div>}
    <ConfirmationDialog open={asking} title="Place a genuine phone call?" confirm="Schedule call" busy={busy} onClose={() => setAsking(false)} onConfirm={place}>This rings a real phone and can use up to {paise(status.maximum_call_paise)} of Sarvam credit.</ConfirmationDialog></Card>
}
