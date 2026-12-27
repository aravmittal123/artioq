import { Copy, ExternalLink, MessageCircle, Send } from 'lucide-react'
import React, { useState } from 'react'
import { refreshAll, request, useQuery } from '../lib/api'
import { label, time } from '../lib/format'
import { Link } from '../lib/router'
import { TelegramStatus } from '../lib/types'
import { Card, Notice, StatusBadge, useAction } from './kit'

const reasons = ['CUSTOMER_NOT_REACHABLE', 'ADDRESS_ISSUE', 'FUTURE_DELIVERY_REQUESTED', 'COD_NOT_READY', 'CUSTOMER_REFUSED']
type Test = { chat_path: string; expires_at: string; awb: string; event_id: string }

/** The failure reason and language of a new disposable sandbox parcel. */
export function TestParcelForm({ busy, disabled, create }: { busy: boolean; disabled: boolean; create: (parcel: { language: string; reason: string }) => void }) {
  const [language, setLanguage] = useState('en')
  const [reason, setReason] = useState(reasons[0])
  return <form className="row" style={{ alignItems: 'flex-end' }} onSubmit={event => { event.preventDefault(); create({ language, reason }) }}>
    <label className="field">Failure reason<select value={reason} onChange={event => setReason(event.target.value)}>{reasons.map(key => <option key={key} value={key}>{label(key)}</option>)}</select></label>
    <label className="field">First message in<select value={language} onChange={event => setLanguage(event.target.value)}>{['en', 'hi', 'hinglish', 'ta'].map(key => <option key={key} value={key}>{label(key)}</option>)}</select></label>
    <button className="button primary" disabled={busy || disabled}><Send size={15} aria-hidden />{busy ? 'Working' : 'Create test parcel'}</button></form>
}

export function WebTestPanel({ base, admin }: { base: string; admin: boolean }) {
  const { data } = useQuery<TelegramStatus>(base + '/telegram')
  const { busy, run } = useAction()
  const [test, setTest] = useState<Test | null>(null)
  if (!data) return null
  return <Card title={<span className="row">Web chat test<StatusBadge value="sandbox" tone="good">Real Dellivery sandbox</StatusBadge></span>}
    description="Play the customer in the web chat. Each test makes a new disposable parcel in the Dellivery sandbox, and a confirmed change is written there and read back. No operational number counts it.">
    <div className="stack">{!data.linked && <Notice tone="warn">This workspace is not linked to the Dellivery sandbox.</Notice>}
      {admin ? <TestParcelForm busy={busy} disabled={!data.linked} create={body => run(async () => { setTest(await request<Test>(base + '/web-tests', { body })); refreshAll() })} /> : <p className="muted">An admin can create test parcels.</p>}
      {test && <div className="start-link" role="status"><p><strong className="num">{test.awb}</strong> is ready. Anyone with this private link can act as its customer until tomorrow, {time(test.expires_at)} IST.</p>
        <div className="row"><a className="button primary" href={test.chat_path} target="_blank" rel="noreferrer"><MessageCircle size={15} aria-hidden />Open the chat</a>
          <button className="button" onClick={() => run(() => navigator.clipboard.writeText(location.origin + test.chat_path), 'Link copied.')}><Copy size={15} aria-hidden />Copy link</button>
          <Link className="button" to={'/app/conversations/' + test.event_id}><ExternalLink size={15} aria-hidden />Watch the conversation</Link></div></div>}</div></Card>
}
