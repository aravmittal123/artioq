import { Ban, Bot, Check, CheckCheck, CircleHelp, Clock, FileText, Hand, MessageCircle, MessageSquareReply, PackageX, RotateCcw, Send, ShieldAlert, Truck, UserRound, X } from 'lucide-react'
import React from 'react'
import { at, day, label, precisely, slots, time } from '../lib/format'
import { Case, JourneyEvent, Message, Stage } from '../lib/types'
import { StatusBadge, Tone } from './kit'

type Look = { title: string; text?: string; tone: Tone; Icon: typeof Bot }

export function describe({ type, data, source }: Pick<JourneyEvent, 'type' | 'data'> & { source?: string | null }): Look {
  const status = data.status as string | undefined
  switch (type) {
    case 'ndr_received': return { title: `Failed delivery${data.attempt ? `, attempt ${data.attempt}` : ''}`, text: label(data.reason as string), tone: 'bad', Icon: PackageX }
    case 'outreach_started': return source === 'simulator' ? { title: 'First message recorded (simulated, not sent)', tone: 'neutral', Icon: MessageCircle } : { title: 'First message written', text: 'In the customer’s language', tone: 'brand', Icon: MessageCircle }
    case 'simulated_reminder': return { title: 'Reminder recorded (simulated, not sent)', tone: 'neutral', Icon: MessageCircle }
    case 'customer_turn': return status === 'CONFIRMED' ? { title: 'Customer said yes', text: 'Tied to the exact offer they were shown', tone: 'good', Icon: Check }
      : status === 'STOP_CONTACT' ? { title: 'Customer asked to stop', tone: 'warn', Icon: Ban } : { title: 'Customer replied', tone: 'info', Icon: MessageSquareReply }
    case 'proposal_created': return { title: `Offer made: ${label(data.action as string).toLowerCase()}`, text: status === 'superseded' ? 'Replaced later. An old yes cannot confirm it.' : offerText(data.action as string, data) || undefined, tone: status === 'superseded' ? 'neutral' : 'brand', Icon: FileText }
    case 'tms_operation': return status === 'reserved' ? { title: 'Change recorded, then sent to the courier', text: 'Saved first, so a crash cannot repeat it', tone: 'info', Icon: Send }
      : status === 'verified' ? { title: 'Courier record matches', text: 'The change is verified', tone: 'good', Icon: CheckCheck }
      : status === 'observed_match' ? { title: 'Courier change verified by a later read', text: 'Settled by reading. Nothing was sent twice.', tone: 'good', Icon: CheckCheck }
      : status === 'requires_human_review' ? { title: 'Courier change needs a person', tone: 'warn', Icon: ShieldAlert } : { title: 'Courier change not applied', tone: 'bad', Icon: X }
    case 'courier_opt_out': return status === 'verified' ? { title: 'Courier confirmed the opt-out', tone: 'good', Icon: CheckCheck } : status === 'reserved' ? { title: 'Opt-out sent to the courier', tone: 'info', Icon: Send } : { title: 'Courier opt-out needs a person', tone: 'warn', Icon: ShieldAlert }
    case 'opt_out': return { title: 'Contact ended', text: 'No further messages or calls', tone: 'warn', Icon: Ban }
    case 'human_requested': return { title: 'Customer asked for a person', tone: 'warn', Icon: Hand }
    case 'ownership_changed': return data.owner === 'HUMAN' ? { title: 'A person took over', text: 'Automation is paused', tone: 'warn', Icon: UserRound } : { title: 'Returned to automation', tone: 'brand', Icon: RotateCcw }
    case 'web_test_created': return status === 'voice' ? { title: 'Administrator created a voice test parcel', text: 'On a disposable Dellivery sandbox parcel', tone: 'brand', Icon: Bot } : { title: 'Administrator opened a web chat test', text: 'On a disposable Dellivery sandbox parcel', tone: 'brand', Icon: MessageCircle }
    case 'telegram_connected': return { title: 'Tester opened the chat in Telegram', text: 'With a private link that works once', tone: 'brand', Icon: MessageCircle }
    case 'telegram_delivery': return status === 'uncertain' ? { title: 'Telegram did not confirm a message', text: 'It is not sent again, so the customer never gets it twice', tone: 'warn', Icon: ShieldAlert } : { title: 'Telegram message not delivered', tone: 'bad', Icon: X }
    case 'operator_message': return { title: 'Operator replied', tone: 'info', Icon: UserRound }
    default: return { title: label(type), text: status && label(status), tone: 'neutral', Icon: CircleHelp }
  }
}

export function offerText(action: string, details: Record<string, unknown>) {
  if (action === 'reattempt') return details.date ? `${day(String(details.date))}, ${(slots[String(details.slot)] ?? '').toLowerCase()}` : ''
  if (action === 'address') return [details.street, details.city, details.pincode].filter(Boolean).join(', ')
  if (action === 'payment-mode') return 'Cash on delivery to prepaid'
  if (action === 'rto') return 'Return the parcel to the sender'
  return ''
}

const actors: Record<string, string> = { ai: 'Artioq', customer: 'Customer', operator: 'Operator', courier: 'Courier', system: 'Artioq' }

export function Timeline({ events }: { events: JourneyEvent[] }) {
  if (!events.length) return <p className="muted">No events recorded yet.</p>
  return <ol className="timeline">{events.map((event, index) => {
    const { title, text, tone, Icon } = describe(event)
    const extra = Object.entries(event.data).filter(([, value]) => value !== null && value !== undefined)
    return <li key={`${event.type}${event.at}${index}`}><span className="timeline-icon" data-tone={tone}><Icon size={15} aria-hidden /></span>
      <div><strong>{title}</strong>{text && <p>{text}</p>}<time dateTime={event.at} title={precisely(event.at)}>{at(event.at)} · {actors[event.actor] ?? label(event.actor)}{event.source === 'simulator' ? ' · simulated' : event.source === 'telegram' ? ' · Telegram' : ''}</time>
        {extra.length > 0 && <details><summary>Details</summary><dl><dt>Exact time</dt><dd>{precisely(event.at)}</dd>{extra.map(([key, value]) => <React.Fragment key={key}><dt>{label(key)}</dt><dd>{String(value)}</dd></React.Fragment>)}</dl></details>}</div></li>
  })}</ol>
}

type Courier = Case['courier']
/** Says whose record a verified change was read from. */
export function CourierBadge({ courier }: { courier: Courier }) {
  return courier === 'simulated' ? <StatusBadge value="simulated">Simulated courier</StatusBadge> : courier === 'sandbox' ? <StatusBadge value="sandbox" tone="good">Real Dellivery sandbox</StatusBadge> : null
}
const verifiedNames: Record<string, string> = { simulated: 'Verified by the simulated courier', sandbox: 'Verified in the Dellivery sandbox' }
const stageNames: Record<string, string> = { failed: 'Failed delivery', contacted: 'First message', resolution: 'Resolution collected', confirmed: 'Customer confirmed', courier: 'Courier update verified' }
const courierNames: Record<string, string> = { uncertain: 'Courier response uncertain, verifying outcome', failed: 'Courier did not apply it', review: 'A person must check the courier', waiting: 'Courier update', stopped: 'No courier change' }
const stageWords: Record<Stage['status'], string> = { done: 'done', current: 'waiting for the customer', waiting: 'not reached', stopped: 'stopped by opt-out', verified: 'verified', uncertain: 'uncertain', failed: 'failed', review: 'needs a person' }

export function Journey({ stages, courier }: { stages: Stage[]; courier?: Courier }) {
  return <ol className="journey" aria-label="Recovery progress">{stages.map((stage, index) => {
    const Icon = stage.status === 'verified' ? CheckCheck : stage.status === 'done' ? Check : stage.status === 'failed' ? X : stage.status === 'uncertain' || stage.status === 'review' ? CircleHelp : stage.status === 'stopped' ? Ban : [PackageX, MessageCircle, FileText, Check, Truck][index]
    return <li key={stage.key} data-status={stage.status} data-reached={!['waiting', 'stopped'].includes(stage.status)}><span className="journey-dot"><Icon size={15} aria-hidden /></span>
      <b>{stage.key === 'courier' ? courierNames[stage.status] ?? verifiedNames[courier ?? ''] ?? stageNames.courier : stageNames[stage.key]}</b><span className="sr-only">{stageWords[stage.status]}</span></li>
  })}</ol>
}

// Live workspaces keep the decision, not the customer's words.
const kept: Record<string, string> = { CONTINUE: 'Replied. The words are not stored.', CONFIRMED: 'Said yes to the offer', STOP_CONTACT: 'Asked to stop', close_politely: 'Sent an abusive message', no_promise: 'Asked for a discount or refund', redirect: 'Asked about something else', human_request: 'Asked for a person', declined: 'Declined the offer' }

const deliveries: Record<string, [string, typeof Bot]> = { sending: ['Sending', Clock], sent: ['Sent', Check], failed: ['Not delivered', X], uncertain: ['Delivery not confirmed', CircleHelp] }

/** `mine` is for the customer's own screen. `phone` looks like the customer's messaging app: tails, a time in each bubble, and ticks once Artioq has the message. */
export function Thread({ messages, pending, played, phone, mine }: { messages: Message[]; pending?: string | null; played?: boolean; phone?: boolean; mine?: boolean }) {
  return <div className={phone ? 'chat phone' : 'chat'}>
    {messages.map(item => { const hidden = item.actor === 'customer' && item.text in kept
      return <div className="bubble" key={item.id} data-actor={item.actor} data-hidden={hidden}>{hidden ? kept[item.text] : item.text}
        <small>{item.actor === 'customer' && item.channel === 'simulator' ? 'Simulated customer' : { customer: mine ? 'You' : 'Customer', operator: 'Delivery team', agent: 'Artioq' }[item.actor] ?? label(item.actor)}{item.channel === 'simulator' && item.actor !== 'customer' ? ' · simulated outreach' : item.channel === 'voice' ? ' · spoken' : item.channel === 'telegram' ? ' · Telegram' : ''} · <time dateTime={item.at} title={precisely(item.at)}>{phone ? time(item.at) : at(item.at)}</time>{phone && item.actor === 'customer' && <CheckCheck size={14} aria-label="Received" />}{item.delivery && <Delivery status={item.delivery} />}</small></div> })}
    {pending && <><div className="bubble" data-actor="customer">{pending}<small>{played ? 'Simulated customer' : mine ? 'You' : 'Customer'} · sending</small></div><div className="bubble" data-actor="agent" role="status"><span className="typing"><i /><i /><i /></span><span className="sr-only">Artioq is replying</span></div></>}
  </div>
}

function Delivery({ status }: { status: string }) {
  const [text, Icon] = deliveries[status] ?? [label(status), CircleHelp]
  return <span className="delivery" data-status={status}><Icon size={13} aria-hidden />{text}</span>
}

const checkNames: Record<string, [string, string, string]> = {
  contact_allowed: ['Contact is allowed', 'Customer opted out', ''],
  automation_in_control: ['Automation is in control', 'A person is in control', ''],
  action_allowed: ['Brand allows this change', 'Brand does not allow this', 'Brand rules: no change requested yet'],
  explicit_yes: ['Explicit yes to this exact offer', 'No yes to this offer yet', 'Explicit yes: no offer yet'],
  courier_record_matches: ['Courier record matches', 'Courier did not apply it', 'Courier record: not checked yet'],
}
export function PolicyChecks({ checks }: { checks: Case['checks'] }) {
  return <ul className="checks">{checks.map(item => { const waiting = item.passed === null || (item.key === 'explicit_yes' && !item.passed)
    const Icon = waiting ? CircleHelp : item.passed ? Check : X
    return <li key={item.key} data-state={waiting ? 'waiting' : item.passed ? 'yes' : 'no'}><Icon size={15} aria-hidden />{checkNames[item.key]?.[item.passed === null ? 2 : item.passed ? 0 : 1] ?? label(item.key)}</li> })}</ul>
}

/** The proposal's own state. "Verified" appears only when the courier's record matched. */
export function Offer({ record }: { record: Case }) {
  const offer = record.proposal
  if (record.opted_out) return <div className="offer" data-state="stopped"><StatusBadge value="OPTED_OUT" tone="warn" /><p>The customer opted out. Nothing more will be sent.</p></div>
  if (!offer || ['superseded', 'collecting'].includes(offer.confirmation)) return <div className="offer"><p className="muted">No active offer. A change is proposed once the customer’s request is clear.</p></div>
  const state = offer.operation ?? offer.confirmation
  const text = offer.operation === 'verified' || offer.operation === 'observed_match' ? record.courier === 'simulated' ? 'The simulated courier’s record shows this change. No real shipment changed.' : record.courier === 'sandbox' ? 'The Dellivery sandbox’s own record shows this change.' : 'The courier’s own record shows this change.' : offer.operation === 'uncertain' ? 'The courier’s answer did not arrive. Artioq reads the record and never sends the change again.'
    : offer.operation === 'rejected' ? 'The courier did not apply this. A person should follow up.' : offer.confirmation === 'pending' ? 'Proposed only. Nothing reaches the courier without a clear yes.' : 'The customer said yes. The courier has not been updated yet.'
  return <div className="offer" data-state={state}><div className="row between"><strong>{label(offer.action)}</strong><StatusBadge value={state} /></div>{offerText(offer.action, offer.details) && <p className="offer-value">{offerText(offer.action, offer.details)}</p>}<p className="muted small">{text}</p></div>
}
