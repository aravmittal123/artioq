import React, { useState } from 'react'
import { useQuery } from '../lib/api'
import { ago, at, number, precisely } from '../lib/format'
import { Component, CourierReport, Evidence, SystemStatus } from '../lib/types'
import { Card, ErrorState, Freshness, LoadingSkeleton, Notice, PageHeader, StatusBadge } from '../ui/kit'
import { Reality } from '../ui/reality'
import { TelegramPanel } from '../ui/telegram'
import { WebTestPanel } from '../ui/webtest'
import { useWorkspace } from './shell'

type Owner = { report: CourierReport; events_stored: number; uncertain_writes: number; reconciled_operations: number }

const words: Record<string, [string, string]> = {
  healthy: ['Healthy', 'The last sync finished, and a full scan has completed.'], synchronizing: ['First scan in progress', 'Pages are being read and saved, but the first full scan has not finished. This is not a fault.'],
  degraded: ['Degraded', 'The latest sync visit failed or ran out of time. Pages already saved are kept, and the next visit continues from the same page.'], stale: ['Out of date', 'No sync has succeeded recently. The scheduler may have stopped.'],
  not_observed: ['Not observed', 'It is configured, but no sync has been recorded yet.'], disabled: ['Not connected', 'No courier account is linked on this server.'],
}
const parts: [keyof SystemStatus, string, Record<string, string>][] = [
  ['database', 'PostgreSQL', { healthy: 'Answered a query for this page just now.' }],
  ['jobs', 'Job runner', { healthy: 'The last scheduler visit finished its jobs.', degraded: 'A job failed on the last visit. It is retried up to three times, then given to a person.', stale: 'No visit in the last 40 minutes.', not_observed: 'No visit has been recorded.' }],
  ['web_chat', 'Customer web chat', { configured: 'Built in. Each customer link is private and expires after 24 hours.' }],
  ['telegram', 'Telegram test bot', { disabled: 'Built but turned off. No message has been sent from this server.', not_observed: 'Turned on. No message has been sent yet.', healthy: 'The last message reached Telegram.', degraded: 'Telegram refused or did not confirm the last message.', stale: 'Turned on. Not used recently.' }],
  ['ai', 'NVIDIA clarification', { disabled: 'Off. Built-in rules handle every reply.', not_observed: 'Set up, but not needed yet. It only suggests a question when a reply is unclear.', healthy: 'NVIDIA answered the last request, and the answer was usable.', degraded: 'NVIDIA did not give a usable answer to the last request, so the built-in reply was sent.', stale: 'Set up. Not needed in the last 40 minutes, so its present health is unknown.' }],
  ['voice', 'Sarvam voice', { disabled: 'Built but turned off. No genuine call has been placed.', configured: 'Turned on by the owner. Every call still passes the safety checks.' }],
  ['outreach', 'Outreach simulator', { simulated: 'First messages and reminders are recorded, not sent to a phone.', disabled: 'Off. First messages and reminders are not scheduled on this server.' }],
  ['evaluator_api', 'Evaluator API', { configured: 'Open. It uses the Dellivery key each evaluator supplies.', disabled: 'Off on this server.' }],
]
const stateNames: Record<string, string> = { healthy: 'Healthy', degraded: 'Degraded', stale: 'Out of date', not_observed: 'Not observed', disabled: 'Turned off', configured: 'Configured', simulated: 'Simulated' }

const flow: { key: string; name: string; component?: keyof SystemStatus; text: string; code: string }[] = [
  { key: 'tms', name: 'Dellivery TMS', component: 'courier', text: 'The source of failed deliveries and the only authority on whether a change happened. Requests share one budget of 30 a minute, with 5 kept free for customers.', code: 'tms.py' },
  { key: 'ingest', name: 'Ingestion and deduplication', component: 'courier', text: 'Reads 50 records a page and saves each page with its checkpoint in one transaction. A repeated record is ignored.', code: 'tms_sync.py' },
  { key: 'db', name: 'PostgreSQL', component: 'database', text: 'Holds every conversation, offer, change and event, and the job queue. Each row belongs to one workspace.', code: 'models.py' },
  { key: 'engine', name: 'Recovery orchestrator', text: 'Runs one customer turn at a time for each conversation, for chat, voice and the evaluator API.', code: 'recovery.py, evaluator.py' },
  { key: 'ai', name: 'Rules and NVIDIA advice', component: 'ai', text: 'Rules read the request in four languages. NVIDIA may suggest which question to ask. It sees only labels and cannot confirm or change anything.', code: 'recovery_intent.py, nvidia.py' },
  { key: 'channel', name: 'Web chat, Telegram and voice', component: 'web_chat', text: 'Customers reply in web chat. Approved testers can use Telegram. Sarvam voice uses the same engine but is off until the owner approves it.', code: 'recovery.py, telegram_chat.py, voice_live.py' },
  { key: 'policy', name: 'Policy and confirmation', text: 'A change needs an allowed action, a current offer and a clear yes. A correction cancels the earlier offer.', code: 'recovery_policy.py, write_authorization.py' },
  { key: 'write', name: 'Writeback and reconciliation', component: 'jobs', text: 'The change is saved before it is sent, sent once with an idempotency key, then checked by reading the courier’s record.', code: 'tms_writes.py, tms_reconciliation.py' },
  { key: 'timeline', name: 'Operations timeline', text: 'Every step is saved as an event and shown on the shipment.', code: 'insights.py' },
]

export default function Integrations() {
  const { base, guest, role, tenant } = useWorkspace()
  const { data: status, error, loading, at: updated, reload } = useQuery<SystemStatus>('/api/v1/system/status', { poll: 30_000 })
  const owner = useQuery<Owner>(guest ? null : base + '/integrations/tms', { poll: 30_000 })
  const { data: evidence } = useQuery<Evidence>('/api/v1/system/evidence', { fresh: 3_600_000 })
  const [node, setNode] = useState('tms')
  const head = <PageHeader title="Integration health" description="What was last observed for each part of the system. Configured does not mean healthy."><Freshness at={updated} loading={loading} reload={() => { reload(); owner.reload() }} /></PageHeader>
  if (!status) return <>{head}{error ? <Card><ErrorState error={error} retry={reload} /></Card> : <LoadingSkeleton rows={4} height={110} text="Checking integrations" />}</>
  const courier = owner.data?.report ?? status.courier
  const chosen = flow.find(item => item.key === node)!
  const sample = evidence?.observed.courier_reads
  const fact = (value: number | null) => value === null ? 'Not observed' : number(value)
  return <>{head}{error && <Notice tone="bad">{error.message} The details below may be out of date.</Notice>}
    {guest && <Notice>These are the live site’s own integrations. Your demo workspace does not use them. Its courier is simulated inside Artioq.</Notice>}
    <Reality />
    <div className="grid">
      <Card className="seven" title={<span className="row">Dellivery TMS<StatusBadge value={courier.state}>{words[courier.state]?.[0]}</StatusBadge></span>} description={words[courier.state]?.[1]}>
        <dl className="facts"><div><dt>Last successful sync visit</dt><dd>{courier.last_batch_success ? `${at(courier.last_batch_success)} (${ago(courier.last_batch_success)})` : 'Not observed'}</dd></div><div><dt>Last failed sync visit</dt><dd>{courier.last_batch_failure ? `${at(courier.last_batch_failure)} (${ago(courier.last_batch_failure)})` : 'None recorded'}</dd></div>
          <div><dt>Last completed full scan</dt><dd>{courier.last_completed_scan ? at(courier.last_completed_scan) : 'Not completed yet'}</dd></div><div><dt>Next page to read</dt><dd className="num">{courier.next_page ? `${number(courier.next_page)}${courier.next_page > 1 ? `, so about ${number((courier.next_page - 1) * 50)} records were read in this scan` : ''}` : 'Not started'}</dd></div>
          {owner.data && <><div><dt>Failed deliveries stored</dt><dd className="num">{number(owner.data.events_stored)}</dd></div><div><dt>Changes still being checked</dt><dd className="num">{number(owner.data.uncertain_writes)}</dd></div><div><dt>Changes settled by a later read</dt><dd className="num">{number(owner.data.reconciled_operations)}</dd></div><div><dt>Workspace ID</dt><dd className="small">{tenant}</dd></div></>}</dl></Card>
      <Card className="five" title="Courier request history" description="Totals since the first request. They do not describe present health, which is shown beside this."><dl className="facts"><div><dt>Requests sent, with repeats</dt><dd className="num">{fact(courier.requests)}</dd></div><div><dt>Separate requests</dt><dd className="num">{courier.requests === null || courier.retries === null ? 'Not observed' : number(courier.requests - courier.retries)}</dd></div><div><dt>Average response time</dt><dd className="num">{courier.average_latency_ms === null ? 'Not observed' : `${number(courier.average_latency_ms)} ms`}</dd></div><div><dt>Repeats after a failed attempt</dt><dd className="num">{fact(courier.retries)}</dd></div><div><dt>Attempts answered with a server error</dt><dd className="num">{fact(courier.server_errors)}</dd></div><div><dt>Rate-limit replies</dt><dd className="num">{fact(courier.rate_limited)}</dd></div><div><dt>Recovered or failed for good</dt><dd>Not recorded</dd></div></dl>
        <p className="small muted" style={{ marginTop: 10 }}>A server error is one failed attempt, not a lost request. A read is tried up to four times. If it still fails, the page is read again on the next visit.</p>
        {sample && <p className="small" style={{ marginTop: 8 }}><strong>Checked separately, {precisely(sample.at)}.</strong> Of {number(sample.reads)} reads, {number(sample.first_try)} worked first time, {number(sample.recovered)} recovered on a repeat and {number(sample.failed)} failed for good. {sample.note}</p>}</Card>
    </div>
    <div className="integrations">{parts.map(([key, name, text]) => { const part = status[key] as Component
      return <section className="card integration" key={key}><div className="row between"><h2>{name}</h2><StatusBadge value={part.state}>{stateNames[part.state]}</StatusBadge></div><p>{text[part.state] ?? 'No further detail.'}</p>{part.observed_at && <p>Observed {ago(part.observed_at)}</p>}</section> })}</div>
    {!guest && <WebTestPanel base={base} admin={role === 'admin'} />}
    {!guest && <TelegramPanel base={base} admin={role === 'admin'} />}
    <Card title="How it fits together" description="Choose a step to see what it does and where it lives in the code.">
      <ol className="flow">{flow.map(item => { const part = item.component === 'courier' ? { state: courier.state } : item.component ? status[item.component] as Component : null
        return <li key={item.key}><button aria-pressed={item.key === node} onClick={() => setNode(item.key)}>{item.name}{part && <StatusBadge value={part.state}>{item.component === 'courier' ? words[part.state]?.[0] : stateNames[part.state]}</StatusBadge>}</button></li> })}</ol>
      <div className="flow-detail" aria-live="polite"><h3>{chosen.name}</h3><p>{chosen.text}</p><p className="small">Code: <code>backend/app/{chosen.code}</code></p></div></Card></>
}
