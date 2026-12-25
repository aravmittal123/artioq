import { Check, PhoneCall, PhoneOff, Send } from 'lucide-react'
import React, { useEffect, useRef, useState } from 'react'
import { put, request, useQuery } from '../lib/api'
import { ago, at, label } from '../lib/format'
import { Message, SystemStatus } from '../lib/types'
import { Thread } from '../ui/case'
import { Card, EmptyState, ErrorState, LoadingSkeleton, Notice, PageHeader, Segments, StatusBadge, useAction } from '../ui/kit'
import { useWorkspace } from './shell'
import { LiveVoice } from './voice-live'

type SimCall = { id: string; status: string; awb: string; language: string; offer_presented: boolean; created_at: string; ended_at: string | null; messages: Message[]; events: { kind: string; at: string }[]; reply?: string | null; suggestions?: string[] }
const path = '/api/v1/demo/voice/calls'
const languages = [['en', 'English'], ['hi', 'हिन्दी'], ['hinglish', 'Hinglish'], ['ta', 'தமிழ்']] as const
const over = ['completed', 'no_answer', 'busy', 'failed', 'cancelled', 'blocked']
const yes: Record<string, string> = { en: 'Yes', hi: 'हाँ', hinglish: 'Haan', ta: 'ஆம்' }

export default function Voice() {
  const { guest } = useWorkspace()
  return <><PageHeader title="Voice recovery" description={guest ? 'Simulate a recovery call. Artioq calls only when messages and a reminder went unanswered.' : 'Calling controls, credit limits and genuine call records.'} />{guest ? <GuestVoice /> : <><LiveVoice /><OwnerSimulations /></>}</>
}

function OwnerSimulations() {
  const { base } = useWorkspace()
  const { data: config } = useQuery<{ voice_simulator_enabled: boolean }>(base + '/operations/capabilities', { fresh: 60_000 })
  const { data } = useQuery<{ id: string; status: string; scheduled_at: string; answered_at: string | null; ended_at: string | null }[]>(config?.voice_simulator_enabled ? base + '/voice-simulator/calls' : null, { poll: 30_000 })
  return <Card title="Simulated calls" description="No phone rings and nothing can reach the courier.">{!config?.voice_simulator_enabled ? <p className="muted">The simulator is off in this workspace. Guest demo workspaces have their own.</p> : data?.length ? <ul className="feed">{data.map(call => <li key={call.id} style={{ gridTemplateColumns: '1fr auto' }}><StatusBadge value={call.status} /><small>{at(call.scheduled_at)}</small></li>)}</ul> : <EmptyState title="No simulated calls" />}</Card>
}

function GuestVoice() {
  const { data: status } = useQuery<SystemStatus>('/api/v1/system/status', { fresh: 60_000 })
  const { data: calls, error, reload } = useQuery<SimCall[]>(path)
  const [language, setLanguage] = useState<typeof languages[number][0]>('en')
  const [open, setOpen] = useState<string | null>(null)
  const [hints, setHints] = useState<string[]>([])
  const { busy, run } = useAction()
  const call = calls?.find(item => item.id === open)
  const save = (value: SimCall) => put(path, [value, ...(calls ?? []).filter(item => item.id !== value.id)])
  const start = () => run(async () => { const value = await request<SimCall>(path, { body: { language } }); setHints(value.suggestions ?? []); save(value); setOpen(value.id) })
  return <>
    <div className="grid"><Card className="eight" title={<span className="row">Call simulator<StatusBadge value="simulated" /></span>} description="Type what the customer says. The same engine used for chat decides what happens."
      actions={(!call || over.includes(call.status)) && <><Segments name="Call language" value={language} options={languages} onChange={setLanguage} /></>}>
      {call ? <Simulator key={call.id} call={call} hints={hints} save={save} /> : <EmptyState title="No call in progress" action={<button className="button primary" disabled={busy} onClick={start}><PhoneCall size={16} aria-hidden />Start a simulated call</button>}>A synthetic customer missed the courier and did not answer a message or a reminder.</EmptyState>}
      {call && over.includes(call.status) && <div className="row" style={{ marginTop: 14 }}><button className="button primary" disabled={busy} onClick={start}><PhoneCall size={16} aria-hidden />Start another call</button></div>}</Card>
      <div className="four stack"><Card title="Genuine calling"><div className="stack-small"><dl className="facts"><div><dt>Provider built for</dt><dd>Sarvam Voice Agents</dd></div><div><dt>On this site</dt><dd>{status ? <StatusBadge value={status.voice.state}>{status.voice.state === 'disabled' ? 'Turned off' : 'Set up by the owner'}</StatusBadge> : '…'}</dd></div><div><dt>In guest workspaces</dt><dd>Not possible</dd></div><div><dt>Genuine calls verified</dt><dd>None yet</dd></div></dl>
        <p className="small muted">Guests cannot place a call or spend credit. The server refuses it, whatever the page shows.</p></div></Card>
        <Card title="Safety rules on a real call"><ul className="checks">{['The customer must agree to talk first', 'A spoken yes goes to a person for review', 'STOP ends the call and all contact', 'Credit is reserved before dialing', 'An unclear call is never repeated'].map(item => <li key={item}><Check size={15} className="good" aria-hidden />{item}</li>)}</ul></Card></div></div>
    <Card title="Your simulated calls">{error && !calls ? <ErrorState error={error} retry={reload} /> : !calls ? <LoadingSkeleton rows={2} /> : calls.length ? <ul className="feed">{calls.map(item => <li key={item.id} style={{ gridTemplateColumns: '1fr auto auto' }}><button className="text-button" onClick={() => setOpen(item.id)}><span className="num">{item.awb}</span> <span className="muted">{label(item.language)}</span></button><StatusBadge value={item.status} /><small>{ago(item.created_at)}</small></li>)}</ul> : <p className="muted">None yet.</p>}</Card></>
}

function Simulator({ call, hints, save }: { call: SimCall; hints: string[]; save: (value: SimCall) => void }) {
  const [text, setText] = useState('')
  const [pending, setPending] = useState<string | null>(null)
  const [turns, setTurns] = useState(0)
  const { busy, run } = useAction()
  const body = useRef<HTMLDivElement>(null)
  useEffect(() => { body.current?.scrollTo({ top: body.current.scrollHeight }) }, [call.messages.length, pending])
  const event = async (kind: string, transcript?: string) => {
    if (transcript) { setPending(transcript); setText('') }
    const value = await run(() => request<SimCall>(`${path}/${call.id}/events`, { body: { event_id: crypto.randomUUID(), kind, ...(transcript ? { transcript } : {}) } }))
    if (value) { save(value); if (transcript) setTurns(count => count + 1) }
    setPending(null)
  }
  const ended = over.includes(call.status)
  const suggestion = turns === 0 && hints[0] ? hints[0] : yes[call.language]
  return <div className="stack"><div className="row between"><div className="row"><StatusBadge value={call.status} /><span className="num">{call.awb}</span></div><span className="small muted">Simulated waveform. There is no audio.</span></div>
    <div className="wave" data-on={call.status === 'active' && !ended} aria-hidden>{Array.from({ length: 28 }, (_, index) => <i key={index} />)}</div>
    {call.status === 'accepted' && <div className="row"><button className="button primary" disabled={busy} onClick={() => event('ringing')}>Ring the phone</button></div>}
    {call.status === 'ringing' && <div className="row"><button className="button primary" disabled={busy} onClick={() => event('answered')}>Answer</button><button className="button" disabled={busy} onClick={() => event('no_answer')}>Don’t answer</button></div>}
    {call.status === 'answered' && <><Notice>Artioq asks: “This is an automated call about your delivery. Is it all right to continue?”</Notice><div className="row"><button className="button primary" disabled={busy} onClick={() => event('consent')}>Agree to talk</button><button className="button" disabled={busy} onClick={() => event('decline_consent')}>Decline</button></div></>}
    {(call.status === 'active' || ended) && <div ref={body} style={{ maxHeight: 340, overflowY: 'auto' }} tabIndex={0} role="log" aria-label="Call transcript"><Thread messages={call.messages} pending={pending} /></div>}
    {call.status === 'active' && <><div className="chips"><button className="chip" disabled={busy} onClick={() => event('final', suggestion)}>{suggestion}</button><button className="chip" disabled={busy} onClick={() => event('final', 'STOP')}>STOP</button></div>
      <form className="composer field" onSubmit={submit => { submit.preventDefault(); if (text.trim()) event('final', text.trim()) }}><textarea rows={1} maxLength={500} aria-label="What the customer says" placeholder="Type what the customer says" value={text} onChange={change => setText(change.target.value)} onKeyDown={key => { if (key.key === 'Enter' && !key.shiftKey && !key.nativeEvent.isComposing) { key.preventDefault(); if (text.trim() && !busy) event('final', text.trim()) } }} /><button className="button primary" disabled={busy || !text.trim()}><Send size={15} aria-hidden />Say</button><button type="button" className="button danger" disabled={busy} onClick={() => event('completed')}><PhoneOff size={15} aria-hidden />End</button></form></>}
    {ended && <Notice tone={call.status === 'completed' ? 'good' : 'info'}>{call.messages.some(item => item.text === 'Confirmation recorded for the simulation.') ? 'The spoken yes was recorded, but nothing was sent to a courier. On a real call it would go to a person for review.' : 'The call ended without a courier change.'}</Notice>}
    <details className="small"><summary className="muted" style={{ cursor: 'pointer' }}>Call events ({call.events.length})</summary><ul className="feed" style={{ marginTop: 10 }}>{call.events.map((item, index) => <li key={index} style={{ gridTemplateColumns: '1fr auto' }}><span>{label(item.kind)}</span><small>{at(item.at)}</small></li>)}</ul></details></div>
}
