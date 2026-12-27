import { CheckCheck, CircleDashed, Loader2, Play, RotateCcw, Square, X } from 'lucide-react'
import React, { useCallback, useEffect, useRef, useState } from 'react'
import { request, useQuery } from '../lib/api'
import { label, number } from '../lib/format'
import { Link } from '../lib/router'
import { Case } from '../lib/types'
import { Journey, Offer, PolicyChecks, Thread, Timeline } from '../ui/case'
import { Card, CaseBadge, EmptyState, ErrorState, LoadingSkeleton, Notice, PageHeader, StatusBadge, Tone } from '../ui/kit'
import { SimulatedCourier } from './case'

type Flow = { id: string; title: string }
type Result = 'change_verified' | 'return_verified' | 'stopped' | 'person' | 'unfinished'
type Row = { event_id: string; scenario: string; language: string; courier_changes: number; replies: number; result: Result; seconds: number | null }
type Report = { runs: Row[]; totals: Record<Result | 'runs' | 'simulated_replies', number> }
type Step = Flow & { status: 'waiting' | 'playing' | 'done' | 'failed'; event?: string }
type Run = { language: string; steps: Step[]; active: number; record: Case | null; pending: string | null; over: boolean; error: string | null }
export type Simulation = { run: Run | null; play: (flows: Flow[], language: string) => void; stop: () => void; close: () => void }

const RESULTS = '/api/v1/demo/simulations'
const outcomes: Record<Result, [string, Tone]> = {
  change_verified: ['Change verified', 'good'], return_verified: ['Return verified', 'good'], stopped: ['Contact stopped', 'neutral'],
  person: ['Person requested', 'warn'], unfinished: ['Not finished', 'neutral'],
}
const names: Record<string, string> = { reschedule: 'Reschedule', wrong_address: 'Correct address', cod_not_ready: 'Cash on delivery', prepaid: 'Switch to prepaid', refused: 'Return', stop: 'STOP', human: 'Ask for a person' }
const name = (flow: { id: string; title?: string }) => names[flow.id] ?? flow.title ?? label(flow.id)
const order = Object.keys(names)
const wait = (ms: number) => new Promise(done => setTimeout(done, ms))

/** Plays the customer through the same routes a visitor uses. Leaving the page stops it before the next reply. */
export function useSimulation(): Simulation {
  const [run, setRun] = useState<Run | null>(null)
  const current = useRef(0)
  useEffect(() => () => { current.current++ }, [])
  const stop = useCallback(() => { current.current++; setRun(value => value && { ...value, pending: null, over: true, steps: value.steps.map(item => item.status === 'playing' ? { ...item, status: 'waiting' } : item) }) }, [])
  const close = useCallback(() => { current.current++; setRun(null) }, [])
  const play = useCallback(async (flows: Flow[], language: string) => {
    const mine = ++current.current
    const live = () => current.current === mine
    const change = (values: Partial<Run>) => { if (live()) setRun(value => value && { ...value, ...values }) }
    const mark = (index: number, values: Partial<Step>) => { if (live()) setRun(value => value && { ...value, steps: value.steps.map((item, at) => at === index ? { ...item, ...values } : item) }) }
    setRun({ language, steps: flows.map(({ id, title }) => ({ id, title, status: 'waiting' })), active: 0, record: null, pending: null, over: false, error: null })
    for (const [index, flow] of flows.entries()) {
      change({ active: index, record: null, pending: null }); mark(index, { status: 'playing' })
      try {
        const started = await request<{ event_id: string; conversation_id: string; suggestions: string[]; case: Case }>('/api/v1/demo/scenarios', { body: { scenario: flow.id, language, automatic: true } })
        mark(index, { event: started.event_id }); change({ record: started.case })
        for (const words of started.suggestions) {
          await wait(1100)
          if (!live()) return
          change({ pending: words })
          const answer = await request<{ case: Case }>(`/api/v1/demo/conversations/${started.conversation_id}/messages`, { body: { text: words } })
          change({ pending: null, record: answer.case })
        }
      } catch (failure) {
        mark(index, { status: 'failed' }); change({ pending: null, over: true, error: (failure as Error).message })
        return
      }
      mark(index, { status: 'done' })
      if (index < flows.length - 1) await wait(1800)
      if (!live()) return
    }
    change({ over: true })
  }, [])
  return { run, play, stop, close }
}

export function SimulationCard({ flows: known, language, simulation }: { flows: Flow[]; language: string; simulation: Simulation }) {
  const flows = [...known].sort((a, b) => order.indexOf(a.id) - order.indexOf(b.id))
  return <Card title={<span className="row">Play automatically<StatusBadge value="simulated" /></span>} description={`Artioq also plays the customer, in ${label(language)}. Watch the chat, the courier check and the timeline.`}
    actions={<button className="button primary" onClick={() => simulation.play(flows, language)}><Play size={15} aria-hidden />Play all {flows.length}</button>}>
    <div className="chips" role="group" aria-label="Play one flow">{flows.map(flow => <button key={flow.id} className="chip" onClick={() => simulation.play([flow], language)}>{name(flow)}</button>)}</div></Card>
}

export function SimulationResults() {
  const { data, error, reload } = useQuery<Report>(RESULTS, { fresh: 0 })
  return data?.runs.length || error ? <Results report={data} error={error} reload={reload} /> : null
}

function Results({ report, error, reload }: { report?: Report; error?: Error; reload: () => void }) {
  const title = 'Simulation results', description = 'Automatic runs in this workspace. They are not customer contact or real deliveries, and no other page counts them.'
  if (!report) return <Card title={title} description={description}>{error ? <ErrorState error={error} retry={reload} /> : <LoadingSkeleton rows={2} />}</Card>
  const { runs, totals } = report
  if (!runs.length) return <Card title={title} description={description}><EmptyState title="No automatic runs yet">Play a flow to see its result here.</EmptyState></Card>
  const numbers = [['Runs', totals.runs], ['Changes verified', totals.change_verified], ['Returns verified', totals.return_verified], ['Contact stopped', totals.stopped], ['Person requested', totals.person]] as const
  return <Card title={title} description={description} flush>
    <dl className="sim-numbers">{numbers.map(([text, value]) => <div key={text}><dt>{text}</dt><dd className="num">{number(value)}</dd></div>)}</dl>
    <div className="table-scroll"><table className="table"><thead><tr><th>Flow</th><th>Language</th><th>Result with the simulated courier</th><th className="right">Changes sent</th><th className="right">Time</th><th><span className="sr-only">Conversation</span></th></tr></thead>
      <tbody>{runs.map(item => <tr key={item.event_id}><td>{name({ id: item.scenario })}</td><td>{label(item.language)}</td><td><StatusBadge value={item.result} tone={outcomes[item.result][1]}>{outcomes[item.result][0]}</StatusBadge></td>
        <td className="right num">{item.courier_changes}</td><td className="right num">{item.seconds === null ? '—' : `${Math.max(1, Math.round(item.seconds))} s`}</td><td className="right"><Link to={'/app/demo?case=' + item.event_id}>Open<span className="sr-only"> {name({ id: item.scenario })}, {label(item.language)}</span></Link></td></tr>)}</tbody></table></div></Card>
}

const icons = { waiting: CircleDashed, playing: Loader2, done: CheckCheck, failed: X }
const states = { waiting: 'not played', playing: 'playing', done: 'played', failed: 'failed' }

export function SimulationView({ simulation }: { simulation: Simulation }) {
  const run = simulation.run!
  const { record: shown, pending, steps, active } = run
  const body = useRef<HTMLDivElement>(null)
  const results = useQuery<Report>(run.over ? RESULTS : null, { fresh: 0, poll: 6000 })
  const count = shown?.messages.length
  useEffect(() => { body.current?.scrollTo({ top: body.current.scrollHeight, behavior: 'smooth' }) }, [count, pending, shown?.event_id])
  const finished = steps.filter(item => item.status === 'done').length
  return <><PageHeader title="Automatic simulation" description={`Both sides are played by Artioq, in ${label(run.language)}. No real customer or courier is involved.`}>
      {run.over ? <><button className="button" onClick={simulation.close}>Back to the lab</button><button className="button primary" onClick={() => simulation.play(steps, run.language)}><RotateCcw size={15} aria-hidden />Play again</button></>
        : <button className="button" onClick={simulation.stop}><Square size={14} aria-hidden />Stop</button>}</PageHeader>
    {steps.length > 1 && <ol className="sim-steps" aria-label="Flows">{steps.map((item, index) => { const Icon = icons[item.status]
      return <li key={item.id} data-status={item.status} aria-current={index === active && !run.over ? 'step' : undefined}><Icon size={15} className={item.status === 'playing' ? 'spin' : ''} aria-hidden />{name(item)}<span className="sr-only">, {states[item.status]}</span></li> })}</ol>}
    <p className="sr-only" role="status">{run.over ? `Simulation ended. ${finished} of ${steps.length} flows played.` : `Playing ${name(steps[active])}`}</p>
    {run.error && <Notice tone="bad"><strong>The simulation stopped.</strong> {run.error}</Notice>}
    {run.over && <Results report={results.data} error={results.error} reload={results.reload} />}
    {!shown ? run.over ? null : <LoadingSkeleton rows={5} height={90} text="Starting the conversation" /> : <>
      <Card><Journey stages={shown.stages} courier={shown.courier} /></Card>
      <div className="lab">
        <section className="card lab-chat" aria-label="Simulated chat"><div className="conversation-head"><div><h2>{name(steps[active])}</h2><p className="small muted">Parcel <span className="num">{shown.awb}</span> · {label(shown.reason)}</p></div><CaseBadge state={shown.state} uncertain={shown.uncertain} optedOut={shown.opted_out} /></div>
          <div className="conversation-body wallpaper" ref={body} tabIndex={0} role="log" aria-label="Messages"><Thread messages={shown.messages} pending={pending} played phone /></div></section>
        <div className="stack"><Card title="Proposed change"><div className="stack"><Offer record={shown} /><PolicyChecks checks={shown.checks} /></div></Card>
          <Card><SimulatedCourier record={shown} /></Card><Card title="Timeline"><Timeline events={shown.timeline} /></Card></div>
      </div></>}</>
}
