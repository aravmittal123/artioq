import { ArrowLeft, LayoutDashboard, Loader2, RotateCcw, Send, Shuffle } from 'lucide-react'
import React, { useEffect, useRef, useState } from 'react'
import { request, useQuery } from '../lib/api'
import { label, slots } from '../lib/format'
import { Link, useSearch } from '../lib/router'
import { Case } from '../lib/types'
import { Journey, Offer, PolicyChecks, Thread, Timeline } from '../ui/case'
import { Card, EmptyState, ErrorState, LoadingSkeleton, Notice, PageHeader, Segments, CaseBadge, useAction } from '../ui/kit'
import { CourierActions, OperatorComposer, Ownership, SimulatedCourier, useCase } from './case'
import { useWorkspace } from './shell'
import { Simulation, SimulationCard, SimulationResults, SimulationView, useSimulation } from './simulation'

export type Scenario = { id: string; title: string; summary: string; reason: string; automatic: boolean }
type Understood = { intent: string; also: string[]; ruled_out: string[]; language: string; slot: string | null; pincode: string | null; needs_clarification: boolean }
export type Speech = typeof languages[number][0]
type Saved = { scenario: string; language?: Speech; suggestions: string[]; replies?: Record<Speech, string[]> }
export const languages = [['en', 'English'], ['hi', 'हिन्दी'], ['hinglish', 'Hinglish'], ['ta', 'தமிழ்']] as const
const KEY = 'artioq:lab'
export const saved = (): Record<string, Saved> => { try { return JSON.parse(sessionStorage.getItem(KEY) ?? '{}') } catch { return {} } }
const anyReply: Record<string, string[]> = { en: ['Please deliver on Monday morning.', 'Yes', 'STOP'], hi: ['सोमवार सुबह भेज दीजिए।', 'हाँ', 'STOP'], hinglish: ['Monday subah bhej dena.', 'Haan', 'STOP'], ta: ['திங்கட்கிழமை காலை அனுப்புங்கள்.', 'ஆம்', 'STOP'] }

/** Adds a failed delivery with its first message, and keeps the suggested replies for this visit. */
export async function startScenario(scenario: string, language: Speech) {
  const result = await request<{ event_id: string; suggestions: string[]; replies: Record<Speech, string[]>; case: Case }>('/api/v1/demo/scenarios', { body: { scenario, language } })
  sessionStorage.setItem(KEY, JSON.stringify({ ...saved(), [result.event_id]: { scenario, language, suggestions: result.suggestions, replies: result.replies } }))
  return result
}

export default function Lab() {
  const { guest } = useWorkspace()
  const [params, set] = useSearch()
  const selected = params.get('case')
  if (!guest) return <EmptyState title="The demo lab belongs to guest workspaces" action={<Link className="button" to="/app/queue">Open the queue</Link>}>Your workspace is connected to real records, so nobody can act as a customer here.</EmptyState>
  return selected ? <Room key={selected} event={selected} leave={() => set({ case: null }, true)} /> : <Home start={event => set({ case: event }, true)} />
}

function Home({ start }: { start: (event: string) => void }) {
  const simulation = useSimulation()
  return simulation.run ? <SimulationView simulation={simulation} /> : <Picker start={start} simulation={simulation} />
}

function Picker({ start, simulation }: { start: (event: string) => void; simulation: Simulation }) {
  const [language, setLanguage] = useState<Speech>('en')
  const [starting, setStarting] = useState('')
  const { data, error, reload } = useQuery<Scenario[]>('/api/v1/demo/scenarios', { fresh: 600_000 })
  const { busy, run } = useAction()
  const launch = (scenario: string) => { setStarting(scenario); run(async () => start((await startScenario(scenario, language)).event_id)) }
  return <><PageHeader title="Customer demo lab" description="Pick a failed delivery and reply as the customer, in your own words. The recovery engine answers live. Only the courier is simulated."><Segments name="Customer language" value={language} options={languages} onChange={setLanguage} /></PageHeader>
    {data && <SimulationCard flows={data.filter(item => item.automatic)} language={language} simulation={simulation} />}
    {error && !data ? <Card><ErrorState error={error} retry={reload} /></Card> : !data ? <LoadingSkeleton rows={4} height={90} /> : <div className="scenarios">{data.map(item => <button key={item.id} className="scenario" data-special={item.id === 'lost_response'} disabled={busy} onClick={() => launch(item.id)}>
      <strong className="row">{busy && starting === item.id && <Loader2 size={15} className="spin" aria-hidden />}{item.title}</strong><span>{item.summary}</span></button>)}</div>}
    <SimulationResults />
    <Notice>Write anything you like, but leave out real personal details. What you type is kept in this private workspace and deleted when it expires.</Notice></>
}

/** `reset` marks the public chat, where the visitor is only the customer and the team's controls stay in the console. */
export function Room({ event, leave, reset }: { event: string; leave: () => void; reset?: () => void }) {
  const { data: record, error, reload, save } = useCase(event)
  const [text, setText] = useState('')
  const [pending, setPending] = useState<string | null>(null)
  const [understood, setUnderstood] = useState<Understood | null>(null)
  const [chosen, setChosen] = useState<Speech | null>(null)
  const { busy, run } = useAction()
  const body = useRef<HTMLDivElement>(null)
  const attempt = useRef({ words: '', id: '' })
  const input = useRef<HTMLTextAreaElement>(null)
  const plan = saved()[event]
  const count = record?.messages.length
  useEffect(() => { body.current?.scrollTo({ top: body.current.scrollHeight, behavior: 'smooth' }) }, [count, pending])
  if (!record) return error ? <Card><ErrorState error={error} retry={reload} /><div className="row" style={{ justifyContent: 'center' }}><button className="button" onClick={leave}>Choose another scenario</button></div></Card> : <LoadingSkeleton rows={5} height={90} text="Opening the conversation" />
  async function send(words: string) {
    if (!words.trim() || busy) return
    setPending(words); setText('')
    // A message sent again after a lost answer keeps its ID, so the server answers it once.
    if (attempt.current.words !== words) attempt.current = { words, id: crypto.randomUUID() }
    const result = await run(() => request<{ understood: Understood; case: Case }>(`/api/v1/demo/conversations/${record!.conversation_id}/messages`, { body: { text: words, message_id: attempt.current.id, proposal_id: record!.proposal?.id ?? null } }))
    if (result) { attempt.current = { words: '', id: '' }; save(result.case); setUnderstood(result.understood) } else setText(words)
    setPending(null); input.current?.focus({ preventScroll: true })
  }
  const finished = record.opted_out || record.state === 'RESOLVED'
  const played = record.played
  const speech = chosen ?? (record.language as Speech | null) ?? 'en'
  const step = record.messages.filter(item => item.actor === 'customer').length
  const planned = plan && (plan.replies?.[speech] ?? plan.suggestions)
  const replies = planned ? planned.slice(Math.min(step, planned.length)) : anyReply[speech]
  const uncertain = record.uncertain
  const dashboard = '/app/conversations/' + event
  return <><PageHeader title={reset ? 'Chat with the AI agent' : played ? 'Simulated conversation' : 'You are the customer'} description={<>Parcel <span className="num">{record.awb}</span> from {record.brand}. {label(record.reason)}.</>}>
      {reset && <button className="button" disabled={busy} onClick={reset}><RotateCcw size={15} aria-hidden />Reset chat</button>}<button className="button" onClick={leave}><Shuffle size={15} aria-hidden />{reset ? 'New scenario' : 'Choose another scenario'}</button>
      {reset && <Link className="button" to={dashboard}><LayoutDashboard size={15} aria-hidden />Inspect in the dashboard</Link>}</PageHeader>
    <Card className="lab-progress"><Journey stages={record.stages} courier={record.courier} /></Card>
    <div className="lab">
      <section className="card lab-chat" aria-label="Customer chat"><div className="conversation-head"><div className="row"><button className="button icon compact quiet" onClick={leave} aria-label="Back to scenarios"><ArrowLeft size={17} aria-hidden /></button><span className="avatar" aria-hidden>{(record.brand ?? 'A').slice(0, 1)}</span><div><h2>{record.brand ?? 'Delivery help'}</h2><p className="small muted">{busy ? 'typing…' : record.owner === 'HUMAN' ? 'A person is replying' : 'Artioq delivery help, simulated chat'}</p></div></div><CaseBadge state={record.state} uncertain={uncertain} optedOut={record.opted_out} /></div>
        <div className="conversation-body wallpaper" ref={body} tabIndex={0} role="log" aria-label="Messages"><Thread messages={record.messages} pending={pending} phone /></div>
        <div className="conversation-foot">
          {uncertain && <Notice tone="warn"><strong>Simulated lost response.</strong> The courier saved the change, but its answer never arrived. Artioq will not send it again. It checks by reading. <div style={{ marginTop: 10 }}><CourierActions record={record} onChange={save} /></div></Notice>}
          {finished && <Notice tone="good">{record.opted_out ? 'Contact ended, and the simulated courier was told once.' : 'Resolved. The simulated courier’s record matches what you confirmed.'} <Link to={dashboard}>Open it in the operations console</Link></Notice>}
          {reset && record.human_requested && !finished && <Notice>{record.owner === 'HUMAN' ? 'A person has taken over.' : 'You asked for a person.'} <Link to={dashboard}>Open this conversation in the dashboard</Link> to {record.owner === 'HUMAN' ? 'reply as' : 'take over as'} the delivery team.</Notice>}
          {record.owner === 'HUMAN' && !reset ? <OperatorComposer record={record} /> : null}
          {played && <Notice>Artioq played the customer in this conversation. It counts only in the simulation results.</Notice>}
          {!played && !finished && !uncertain && <div className="row between"><span className="small muted">Reply in</span><Segments name="Language to reply in" value={speech} options={languages} onChange={setChosen} /></div>}
          {!played && !finished && !uncertain && replies.length > 0 && <div className="chips" aria-label="Suggested replies">{replies.map(words => <button key={words} className="chip" disabled={busy} onClick={() => send(words)}>{words}</button>)}</div>}
          {!played && !record.opted_out && <form className="composer field" onSubmit={event => { event.preventDefault(); send(text) }}><textarea ref={input} rows={1} maxLength={500} aria-label="Reply as the customer" placeholder="Type a reply" value={text} onChange={event => setText(event.target.value)}
            onKeyDown={event => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); send(text) } }} /><button className="button primary" disabled={busy || !text.trim()}><Send size={15} aria-hidden />Send</button></form>}
        </div></section>
      <div className="stack">{!played && <Card title="What Artioq understood" description="Structured decisions from the last reply.">
          {understood ? <dl className="facts"><div><dt>Request</dt><dd>{understood.intent === 'unknown' ? 'No new request' : label(understood.intent)}</dd></div><div><dt>Language of the reply</dt><dd>{label(understood.language)}</dd></div>{understood.slot && <div><dt>Time of day</dt><dd>{slots[understood.slot]}</dd></div>}
            {understood.pincode && <div><dt>PIN code (masked)</dt><dd className="num">{understood.pincode}</dd></div>}{understood.ruled_out.length > 0 && <div><dt>Ruled out by the customer</dt><dd>{understood.ruled_out.map(label).join(', ')}</dd></div>}{understood.intent !== 'unknown' && <div><dt>Clear enough to act on</dt><dd>{understood.needs_clarification ? 'No, Artioq asks first' : 'Yes'}</dd></div>}</dl> : <p className="muted">Send a reply to see how it is read.</p>}</Card>}
        <Card title="Proposed change"><div className="stack"><Offer record={record} /><PolicyChecks checks={record.checks} /></div></Card>
        <Card><div className="stack"><SimulatedCourier record={record} />{!finished && !reset && <div className="row"><Ownership record={record} />{record.owner !== 'HUMAN' && <span className="small muted">Step in as the delivery team.</span>}</div>}</div></Card>
        <Card title="Timeline" description="Every saved step of this conversation, oldest first."><Timeline events={record.timeline} /></Card></div>
    </div></>
}
