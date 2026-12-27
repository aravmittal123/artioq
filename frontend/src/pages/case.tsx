import { ExternalLink, PlayCircle, RotateCcw, Send, UserRound } from 'lucide-react'
import React, { useEffect, useRef, useState } from 'react'
import { put, refreshAll, request, useQuery } from '../lib/api'
import { at, label, slots, today } from '../lib/format'
import { Link } from '../lib/router'
import { Case } from '../lib/types'
import { CourierBadge, Journey, Offer, PolicyChecks, Thread, Timeline } from '../ui/case'
import { Card, CaseBadge, ErrorState, LoadingSkeleton, Notice, StatusBadge, useAction } from '../ui/kit'
import { useWorkspace } from './shell'
import { VoiceEligibility } from './voice-live'

export function useCase(event: string | null) {
  const { base } = useWorkspace()
  const path = event && `${base}/operations/cases/${encodeURIComponent(event)}`
  return { ...useQuery<Case>(path, { poll: 12_000, fresh: 3000 }), save: (value: Case) => { if (path) put(path, value) } }
}

const open = ['NEW', 'CONTACTED', 'COLLECTING', 'AWAITING_CONFIRMATION', 'NEEDS_REVIEW', 'HUMAN_OWNED']

export function Ownership({ record }: { record: Case }) {
  const { base } = useWorkspace()
  const { busy, run } = useAction()
  if (!record.conversation_id || record.opted_out || !open.includes(record.state)) return null
  const human = record.owner === 'HUMAN'
  const move = () => run(async () => { await request(`${base}/conversations/${record.conversation_id}/ownership/${human ? 'release' : 'takeover'}`, { body: { reason: human ? 'resolution_check' : record.human_requested ? 'customer_request' : 'operator_review' } }); refreshAll() },
    human ? 'Automation is back in control.' : 'You are in control. Automation is paused.')
  return <button className="button compact" disabled={busy} onClick={move}>{human ? <RotateCcw size={14} aria-hidden /> : <UserRound size={14} aria-hidden />}{human ? 'Return to automation' : 'Take over'}</button>
}

export function OperatorComposer({ record }: { record: Case }) {
  const { base } = useWorkspace()
  const { busy, run } = useAction()
  const [text, setText] = useState('')
  if (record.owner !== 'HUMAN' || record.opted_out) return null
  const send = () => run(async () => { await request(`${base}/operations/conversations/${record.conversation_id}/messages`, { body: { text: text.trim() } }); setText(''); refreshAll() })
  return <><Notice tone="warn"><strong>A person is in control.</strong> Artioq will not reply or change the shipment until you return it.</Notice>
    <form className="composer field" onSubmit={event => { event.preventDefault(); if (text.trim()) send() }}><textarea aria-label="Reply to the customer" rows={1} maxLength={2000} placeholder="Reply as the delivery team" value={text} onChange={event => setText(event.target.value)}
      onKeyDown={event => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); if (text.trim() && !busy) send() } }} /><button className="button primary" disabled={busy || !text.trim()}><Send size={15} aria-hidden />Send</button></form></>
}

/** Courier and proposal actions. Each one calls the same guarded route as before. */
export function CourierActions({ record, onChange }: { record: Case; onChange?: (value: Case) => void }) {
  const { base, guest } = useWorkspace()
  const { busy, run } = useAction()
  const [date, setDate] = useState('')
  const [slot, setSlot] = useState('morning')
  const [link, setLink] = useState('')
  const offer = record.proposal
  if (guest) return record.uncertain ? <button className="button primary" disabled={busy} onClick={() => run(async () => { const result = await request<{ case: Case }>(`/api/v1/demo/conversations/${record.conversation_id}/check-courier`, { method: 'POST' }); onChange?.(result.case); refreshAll() }, 'The courier record was read again.')}>Check the courier now</button> : null
  const applicable = offer?.action === 'reattempt' && offer.confirmation === 'confirmed' && record.owner === 'AI' && !record.opted_out && !['verified', 'observed_match', 'rejected'].includes(offer.operation ?? '')
  const proposable = !record.opted_out && offer?.confirmation !== 'confirmed' && ['NEW', 'CONTACTED', 'COLLECTING', 'AWAITING_CONFIRMATION'].includes(record.state)
  return <div className="stack-small">
    {applicable && <button className="button primary" disabled={busy} onClick={() => run(async () => { await request(`${base}/tms/reattempts/${offer.id}${offer.operation === 'uncertain' ? '?reconcile=true' : ''}`, { method: 'POST' }); refreshAll() }, 'The courier record was checked.')}>{offer.operation === 'uncertain' ? 'Check courier state' : 'Apply confirmed slot'}</button>}
    {proposable && <form className="row" style={{ alignItems: 'flex-end' }} onSubmit={event => { event.preventDefault(); run(async () => { const data = await request<{ chat_path: string }>(`${base}/recovery/${record.event_id}/reattempt`, { body: { date, slot } }); if (data.chat_path.startsWith('/recovery?')) setLink(data.chat_path); refreshAll() }, 'Offer created.') }}>
      <label className="field">New delivery date<input type="date" required min={today()} max={today(3)} value={date} onChange={event => setDate(event.target.value)} /></label>
      <label className="field">Slot<select value={slot} onChange={event => setSlot(event.target.value)}>{Object.entries(slots).map(([key, name]) => <option key={key} value={key}>{name}</option>)}</select></label><button className="button" disabled={busy}>Create offer</button></form>}
    {link && !record.opted_out && <a className="button" href={link} target="_blank" rel="noreferrer"><ExternalLink size={14} aria-hidden />Open the customer’s link</a>}
  </div>
}

export function SimulatedCourier({ record }: { record: Case }) {
  const courier = record.simulated_courier
  if (!courier) return null
  return <div><h3>Simulated courier</h3><dl className="facts"><div><dt>Changes received</dt><dd className="num">{courier.changes_received}</dd></div><div><dt>Answering</dt><dd>{courier.answering ? 'Yes' : 'No, its replies are being lost'}</dd></div>
    {courier.answering && courier.next_attempt && <div><dt>Its record shows</dt><dd>{courier.next_attempt.date}, {courier.next_attempt.slot}</dd></div>}</dl></div>
}

export function Overview({ record }: { record: Case }) {
  return <dl className="facts"><div><dt>Brand</dt><dd>{record.brand ?? 'Not given'}</dd></div><div><dt>Failure reason</dt><dd>{label(record.reason)}</dd></div><div><dt>Failed attempt</dt><dd>{record.attempt}, {at(record.occurred_at)}</dd></div>
    <div><dt>Payment</dt><dd>{record.payment_mode === 'COD' ? 'Cash on delivery' : label(record.payment_mode)}</dd></div><div><dt>Language</dt><dd>{record.language ? label(record.language) : 'Not known yet'}</dd></div><div><dt>In control</dt><dd>{record.owner === 'HUMAN' ? 'A person' : record.owner ? 'Automation' : 'Not started'}</dd></div>
    <div><dt>Customer</dt><dd>Name and phone are not stored</dd></div></dl>
}

export function CaseView({ event }: { event: string }) {
  const { base, guest, role } = useWorkspace()
  const { data: record, error, reload } = useCase(event)
  const [offset, setOffset] = useState(0)
  const older = useQuery<Case>(offset ? `${base}/operations/cases/${encodeURIComponent(event)}?message_offset=${offset}` : null)
  const heading = useRef<HTMLHeadingElement>(null)
  const loaded = Boolean(record)
  useEffect(() => heading.current?.focus(), [loaded])
  if (!record) return error ? <ErrorState error={error} retry={reload} /> : <LoadingSkeleton rows={6} height={56} text="Loading shipment" />
  const shown = offset && older.data ? older.data : record
  return <>
    <div className="row between"><div><h2 ref={heading} tabIndex={-1} style={{ fontSize: 20, outline: 'none' }}>{record.awb}</h2><p className="muted">{record.brand}</p></div><div className="row"><CourierBadge courier={record.courier} /><CaseBadge state={record.state} uncertain={record.uncertain} optedOut={record.opted_out} />{record.human_requested && record.owner !== 'HUMAN' && <StatusBadge value="attention" tone="warn">Asked for a person</StatusBadge>}</div></div>
    <Journey stages={record.stages} courier={record.courier} />
    <Card title="Recovery action" level="h3"><div className="stack"><Offer record={record} /><CourierActions record={record} /><PolicyChecks checks={record.checks} /></div></Card>
    <Card title="Conversation" level="h3" actions={<><Ownership record={record} />{guest && !record.played && record.conversation_id && !record.opted_out && <Link className="button compact" to={'/app/demo?case=' + event}><PlayCircle size={14} aria-hidden />Reply as customer</Link>}</>}>
      <div className="stack">{shown.messages.length ? <Thread messages={shown.messages} /> : <p className="muted">The customer has not been contacted yet.</p>}
        <div className="row">{shown.has_older_messages && <button className="button compact" onClick={() => setOffset(offset + 50)}>Older messages</button>}{offset > 0 && <button className="button compact" onClick={() => setOffset(Math.max(0, offset - 50))}>Newer messages</button>}</div><OperatorComposer record={record} /></div></Card>
    {!guest && record.conversation_id && <VoiceEligibility conversation={record.conversation_id} admin={role === 'admin'} />}
    <Card title="Shipment timeline" level="h3" description="Saved events only, oldest first."><Timeline events={record.timeline} /></Card>
    <Card title="Details" level="h3"><Overview record={record} /></Card>
    {record.simulated_courier && <Card><SimulatedCourier record={record} /></Card>}
  </>
}
