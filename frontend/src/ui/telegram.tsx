import { Copy, ExternalLink, Plug, Send } from 'lucide-react'
import React, { useState } from 'react'
import { refreshAll, request, useQuery } from '../lib/api'
import { at, label, time } from '../lib/format'
import { Link } from '../lib/router'
import { Case, TelegramStatus } from '../lib/types'
import { Card, Notice, StatusBadge, useAction } from './kit'

const states = { waiting: 'Waiting for Start', connected: 'Connected', closed: 'Moved to a newer test', expired: 'Link expired' }

export function TelegramFacts({ telegram }: { telegram: NonNullable<Case['telegram']> }) {
  return <div><h3>Telegram test</h3><dl className="facts"><div><dt>Chat</dt><dd>{states[telegram.status]}</dd></div>{telegram.tester && <div><dt>Approved tester</dt><dd>{telegram.tester}</dd></div>}
    {telegram.connected_at && <div><dt>Connected</dt><dd>{at(telegram.connected_at)}</dd></div>}</dl><p className="small muted">A genuine chat with a tester about a sandbox parcel. No operational number counts it.</p></div>
}

const reasons = ['CUSTOMER_NOT_REACHABLE', 'ADDRESS_ISSUE', 'FUTURE_DELIVERY_REQUESTED', 'COD_NOT_READY', 'CUSTOMER_REFUSED']
type Test = { url: string; expires_at: string; awb: string; event_id: string }

export function TelegramPanel({ base, admin }: { base: string; admin: boolean }) {
  const { data } = useQuery<TelegramStatus>(base + '/telegram')
  const { busy, run } = useAction()
  const [language, setLanguage] = useState('en')
  const [reason, setReason] = useState(reasons[0])
  const [test, setTest] = useState<Test | null>(null)
  if (!data || data.state === 'disabled') return null
  const waiting = data.missing.length > 0
  return <Card title={<span className="row">Telegram test chats<StatusBadge value={data.state} tone={waiting ? 'warn' : 'brand'}>{waiting ? 'Setup not finished' : 'Ready'}</StatusBadge></span>}
    description="Each test makes a new disposable parcel in the Dellivery sandbox. Only approved accounts can open its link, and nobody is messaged first.">
    <div className="stack">
      {waiting && <Notice tone="warn">Set these in Render: <strong>{data.missing.join(', ')}</strong></Notice>}
      {!data.linked && <Notice tone="warn">This workspace is not linked to the Dellivery sandbox.</Notice>}
      <dl className="facts"><div><dt>Bot</dt><dd>{data.bot ? '@' + data.bot : 'Not set'}</dd></div><div><dt>Approved testers</dt><dd>{data.testers.join(', ') || 'None yet'}</dd></div></dl>
      {admin ? <>
        <div className="row"><button className="button" disabled={busy} onClick={() => run(() => request(base + '/telegram/connect', { method: 'POST' }), 'Telegram will now deliver messages to Artioq.')}><Plug size={15} aria-hidden />Connect the bot</button><span className="small muted">Once after each change of token, secret or address.</span></div>
        <form className="row" style={{ alignItems: 'flex-end' }} onSubmit={event => { event.preventDefault(); run(async () => { setTest(await request<Test>(base + '/telegram/tests', { body: { language, reason } })); refreshAll() }) }}>
          <label className="field">Failure reason<select value={reason} onChange={event => setReason(event.target.value)}>{reasons.map(key => <option key={key} value={key}>{label(key)}</option>)}</select></label>
          <label className="field">First message in<select value={language} onChange={event => setLanguage(event.target.value)}>{['en', 'hi', 'hinglish', 'ta'].map(key => <option key={key} value={key}>{label(key)}</option>)}</select></label>
          <button className="button primary" disabled={busy || waiting || !data.linked}><Send size={15} aria-hidden />{busy ? 'Working' : 'Create test parcel'}</button></form>
        {test && <div className="start-link" role="status"><p><strong className="num">{test.awb}</strong> is ready. The link works once, until {time(test.expires_at)} IST.</p>
          <div className="row"><a className="button primary" href={test.url} target="_blank" rel="noreferrer"><ExternalLink size={15} aria-hidden />Open in Telegram</a>
            <button className="button" onClick={() => run(() => navigator.clipboard.writeText(test.url), 'Link copied.')}><Copy size={15} aria-hidden />Copy link</button><Link className="button" to={'/app/conversations/' + test.event_id}>Watch the conversation</Link></div></div>}
      </> : <p className="muted">An admin can create test parcels.</p>}
    </div></Card>
}
