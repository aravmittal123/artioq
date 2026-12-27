import { ExternalLink } from 'lucide-react'
import React, { useState } from 'react'
import { useQuery } from '../lib/api'
import { label, number, precisely } from '../lib/format'
import { Evidence, Speed, Suite } from '../lib/types'
import { REPOSITORY } from '../lib/links'
import { BarList, ChartCard, DataTable } from '../ui/charts'
import { Card, ErrorState, LoadingSkeleton, Notice, PageHeader, Segments, StatusBadge } from '../ui/kit'
import { Reality } from '../ui/reality'

const modes = [['', 'All evidence'], ['live', 'Real courier'], ['simulated', 'Simulated'], ['local', 'Local tests'], ['none', 'Not verified']] as const
const modeNames: Record<string, [string, 'good' | 'brand' | 'info']> = { live: ['Real courier sandbox', 'good'], simulated: ['Simulated', 'brand'], local: ['Local tests', 'info'] }

const proofs = { genuine: ['Genuine', 'good'], owner: ['Reported by the owner', 'neutral'], local: ['Local tests', 'info'], missing: ['Not collected', 'warn'], not_run: ['Not run', 'warn'] } as const
const seconds = (ms?: number) => ms === undefined ? '—' : ms < 1000 ? `${number(Math.round(ms * 10) / 10)}\u00a0ms` : `${(ms / 1000).toFixed(2)}\u00a0s`
const when = (at: string | null) => !at ? 'Not run' : at.length === 10 ? new Date(at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' }) : precisely(at)
const count = (value: number | null) => value === null ? '—' : number(value)

function Suites({ rows }: { rows: Suite[] }) {
  return <div className="table-scroll"><table className="table"><thead><tr><th>Test</th><th>Evidence</th><th className="right">Cases</th><th className="right">Passed</th><th className="right">Failed</th><th className="right">Skipped</th><th>When and which code</th></tr></thead><tbody>{rows.map((item, index) => <tr key={item.id + index}>
    <td style={{ minWidth: 260 }}><a href={`${REPOSITORY}/blob/main/${item.document}`} target="_blank" rel="noreferrer">{item.title}<ExternalLink size={12} style={{ marginLeft: 5 }} aria-hidden /></a><div className="small muted">{item.note}</div></td><td>{item.cases === null ? <StatusBadge value="not_run">Not run</StatusBadge> : <><StatusBadge value={item.mode} tone={modeNames[item.mode][1]}>{modeNames[item.mode][0]}</StatusBadge><div className="small muted">{item.environment}</div></>}</td>
    <td className="right num">{count(item.cases)}</td><td className="right num">{count(item.passed)}</td><td className="right num">{count(item.failed)}</td><td className="right num">{count(item.skipped)}</td><td className="small num">{when(item.at)}{item.revision && <div className="muted">Revision {item.revision}</div>}</td></tr>)}</tbody></table></div>
}

function Performance({ title, description, runs }: { title: string; description: string; runs: Speed[] }) {
  return <Card className="six" title={title} description={description} flush>{runs.map(run => <section key={run.title} className="speed"><h3>{run.title}</h3><p className="small muted">{run.environment}. {when(run.at)}, revision {run.revision}. {run.note}</p>
    <DataTable head={['Step', 'Samples', 'Median', 'P95', 'Slowest']} rows={run.rows.map(row => [row.name, row.samples, seconds(row.median_ms), seconds(row.p95_ms), seconds(row.max_ms)])} /></section>)}</Card>
}

export default function Evaluation() {
  const { data, error, reload } = useQuery<Evidence>('/api/v1/system/evidence', { fresh: 3_600_000 })
  const [mode, setMode] = useState<typeof modes[number][0]>('')
  const head = <PageHeader title="Evaluation lab" description="Saved results from the repository’s own evaluation runs. Opening this page runs nothing." />
  if (!data) return <>{head}{error ? <Card><ErrorState error={error} retry={reload} /></Card> : <LoadingSkeleton rows={4} height={110} text="Loading evidence" />}</>
  const { pilot, telegram } = data
  const replay = data.suites.find(item => item.id === 'pilot')
  const local: Speed[] = replay?.at ? [...data.performance.local, { title: 'Pilot replay', environment: 'Local server, database and simulated courier', at: replay.at, revision: replay.revision ?? 'not recorded', note: 'An earlier run, not repeated since.', rows: pilot.speed }] : data.performance.local
  const suites = data.suites.filter(item => !mode || (mode === 'none' ? item.cases === null : item.mode === mode && item.cases !== null))
  return <>{head}<Reality />
    <Notice tone="warn"><strong>How to read this.</strong> The rules were developed with the pilot sample in view, and its courier was simulated. A perfect score there does not predict accuracy on hidden tests or new customers.</Notice>
    <dl className="metrics">
      <div className="metric" data-lead><dt>Pilot conversations matched</dt><dd>{pilot.matched} of {pilot.conversations}</dd><dd className="note">Simulated courier</dd></div><div className="metric"><dt>Change details matched</dt><dd>{pilot.details.matched} of {pilot.details.annotated}</dd><dd className="note">Where the pilot gives exact details</dd></div>
      <div className="metric"><dt>Requests recognised</dt><dd>{pilot.intents.matched} of {pilot.intents.labelled}</dd><dd className="note">Cases with a supported label</dd></div><div className="metric"><dt>Pilot failed deliveries</dt><dd>{number(pilot.events)}</dd><dd className="note">Parsed without errors</dd></div><div className="metric"><dt>Languages</dt><dd>{pilot.languages.length}</dd><dd className="note">{pilot.languages.map(item => label(item.name)).join(', ')}</dd></div></dl>
    <Card title="Evidence by test" description={`Collected ${precisely(data.generated_at)} at revision ${data.revision}, unless a row says otherwise.`} actions={<Segments name="Evidence type" value={mode} options={modes} onChange={setMode} />} flush>
      <Suites rows={suites} />
      {data.earlier.length > 0 && !mode && <details className="earlier"><summary>Earlier runs of the automated tests, kept as they were</summary><Suites rows={data.earlier} /></details>}</Card>
    <Card title="Genuine Telegram integration" description={`One chat by an approved tester about a disposable parcel in the Dellivery sandbox, ${precisely(telegram.at)}, revision ${telegram.revision}. ${telegram.note}`} flush>
      <div className="table-scroll"><table className="table"><thead><tr><th>Check</th><th>Proof</th><th>Result</th></tr></thead><tbody>{telegram.checks.map(item => <tr key={item.name}><td>{item.name}</td><td><StatusBadge value="" tone={proofs[item.proof][1]}>{proofs[item.proof][0]}</StatusBadge></td><td style={{ minWidth: 240 }}>{item.result}<div className="small muted">{item.detail}</div></td></tr>)}</tbody></table></div></Card>
    <div className="grid">
      <Performance title="Local engine performance" description="One computer with a local database and a simulated courier. The network is left out, so a customer never sees these times." runs={local} />
      <Performance title="Hosted end-to-end performance" description="The live site over the internet, timed from outside. This is what a customer waits." runs={data.performance.hosted} />
    </div>
    <div className="grid">
      <ChartCard className="six" title="Pilot results by outcome" description="Matched cases for each expected action." table={{ head: ['Expected action', 'Cases', 'Matched'], rows: pilot.outcomes.map(item => [label(item.name), item.cases, item.matched]) }}><BarList name="Pilot outcomes" unit="pilot conversations" total={pilot.conversations} items={pilot.outcomes.map(item => ({ key: item.name, label: label(item.name), value: item.cases, note: `${item.matched} of ${item.cases} matched` }))} /></ChartCard>
      <ChartCard className="six" title="Pilot results by language" table={{ head: ['Language', 'Cases', 'Matched'], rows: pilot.languages.map(item => [label(item.name), item.cases, item.matched]) }}><BarList name="Pilot languages" unit="pilot conversations" total={pilot.conversations} items={pilot.languages.map(item => ({ key: item.name, label: `${label(item.name)}, ${item.matched} of ${item.cases} matched`, value: item.cases, note: `${item.matched} of ${item.cases} matched` }))} /></ChartCard>
      <Card className="six" title="Safety in the pilot replay" flush><DataTable head={['Rule', 'Expected', 'Observed']} rows={pilot.safety.map(item => [item.name, item.expected, item.of === null ? String(item.observed) : `${item.observed} of ${item.of}`])} /></Card>
      <Card className="six" title="Known limits"><ul className="stack-small" style={{ listStyle: 'disc', paddingLeft: 18 }}>{data.limitations.map(item => <li key={item}>{item}</li>)}</ul></Card>
    </div></>
}
