import { ExternalLink } from 'lucide-react'
import React, { useState } from 'react'
import { useQuery } from '../lib/api'
import { label, number, precisely } from '../lib/format'
import { Evidence } from '../lib/types'
import { REPOSITORY } from '../lib/links'
import { BarList, ChartCard, DataTable } from '../ui/charts'
import { Card, ErrorState, LoadingSkeleton, Notice, PageHeader, Segments, StatusBadge } from '../ui/kit'

const modes = [['', 'All evidence'], ['live', 'Real courier'], ['simulated', 'Simulated'], ['local', 'Local tests']] as const
const modeNames: Record<string, [string, 'good' | 'brand' | 'info']> = { live: ['Real courier sandbox', 'good'], simulated: ['Simulated', 'brand'], local: ['Local tests', 'info'] }

export default function Evaluation() {
  const { data, error, reload } = useQuery<Evidence>('/api/v1/system/evidence', { fresh: 3_600_000 })
  const [mode, setMode] = useState<typeof modes[number][0]>('')
  const head = <PageHeader title="Evaluation lab" description="Saved results from the repository’s own evaluation runs. Opening this page runs nothing." />
  if (!data) return <>{head}{error ? <Card><ErrorState error={error} retry={reload} /></Card> : <LoadingSkeleton rows={4} height={110} text="Loading evidence" />}</>
  const { pilot } = data
  const suites = data.suites.filter(item => !mode || item.mode === mode)
  const count = (value: number | null) => value === null ? '—' : number(value)
  return <>{head}
    <Notice tone="warn"><strong>How to read this.</strong> The rules were developed with the pilot sample in view, and its courier was simulated. A perfect score there does not predict accuracy on hidden tests or new customers.</Notice>
    <dl className="metrics">
      <div className="metric" data-lead><dt>Pilot conversations matched</dt><dd>{pilot.matched} of {pilot.conversations}</dd><dd className="note">Simulated courier</dd></div><div className="metric"><dt>Change details matched</dt><dd>{pilot.details.matched} of {pilot.details.annotated}</dd><dd className="note">Where the pilot gives exact details</dd></div>
      <div className="metric"><dt>Requests recognised</dt><dd>{pilot.intents.matched} of {pilot.intents.labelled}</dd><dd className="note">Cases with a supported label</dd></div><div className="metric"><dt>Pilot failed deliveries</dt><dd>{number(pilot.events)}</dd><dd className="note">Parsed without errors</dd></div><div className="metric"><dt>Languages</dt><dd>{pilot.languages.length}</dd><dd className="note">{pilot.languages.map(item => label(item.name)).join(', ')}</dd></div></dl>
    <Card title="Evidence by test" description={`Collected ${precisely(data.generated_at)} at revision ${data.revision}, unless a row says otherwise.`} actions={<Segments name="Evidence type" value={mode} options={modes} onChange={setMode} />} flush>
      <div className="table-scroll"><table className="table"><thead><tr><th>Test</th><th>Evidence</th><th className="right">Cases</th><th className="right">Passed</th><th className="right">Failed</th><th className="right">Skipped</th><th>When and which code</th></tr></thead><tbody>{suites.map(item => <tr key={item.id}>
        <td style={{ minWidth: 260 }}><a href={`${REPOSITORY}/blob/main/${item.document}`} target="_blank" rel="noreferrer">{item.title}<ExternalLink size={12} style={{ marginLeft: 5 }} aria-hidden /></a><div className="small muted">{item.note}</div></td><td>{item.cases === null ? <StatusBadge value="not_run">Not run</StatusBadge> : <><StatusBadge value={item.mode} tone={modeNames[item.mode][1]}>{modeNames[item.mode][0]}</StatusBadge><div className="small muted">{item.environment}</div></>}</td>
        <td className="right num">{count(item.cases)}</td><td className="right num">{count(item.passed)}</td><td className="right num">{count(item.failed)}</td><td className="right num">{count(item.skipped)}</td><td className="small num">{!item.at ? 'Not run' : item.at.length === 10 ? new Date(item.at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' }) : precisely(item.at)}{item.revision && <div className="muted">Revision {item.revision}</div>}</td></tr>)}</tbody></table></div></Card>
    <div className="grid">
      <ChartCard className="six" title="Pilot results by outcome" description="Matched cases for each expected action." table={{ head: ['Expected action', 'Cases', 'Matched'], rows: pilot.outcomes.map(item => [label(item.name), item.cases, item.matched]) }}><BarList name="Pilot outcomes" unit="pilot conversations" total={pilot.conversations} items={pilot.outcomes.map(item => ({ key: item.name, label: label(item.name), value: item.cases, note: `${item.matched} of ${item.cases} matched` }))} /></ChartCard>
      <ChartCard className="six" title="Pilot results by language" table={{ head: ['Language', 'Cases', 'Matched'], rows: pilot.languages.map(item => [label(item.name), item.cases, item.matched]) }}><BarList name="Pilot languages" unit="pilot conversations" total={pilot.conversations} items={pilot.languages.map(item => ({ key: item.name, label: `${label(item.name)}, ${item.matched} of ${item.cases} matched`, value: item.cases, note: `${item.matched} of ${item.cases} matched` }))} /></ChartCard>
      <Card className="six" title="Safety in the pilot replay" flush><DataTable head={['Rule', 'Expected', 'Observed']} rows={pilot.safety.map(item => [item.name, item.expected, item.of === null ? String(item.observed) : `${item.observed} of ${item.of}`])} /></Card>
      <Card className="six" title="Engine speed, local" description="One computer and a local database. Network and the real courier are not included." flush><DataTable head={['Step', 'Samples', 'Median', 'P95']} rows={pilot.speed.map(item => [item.name, item.samples, `${item.median_ms} ms`, `${item.p95_ms} ms`])} /></Card>
      <Card title="Known limits"><ul className="stack-small" style={{ listStyle: 'disc', paddingLeft: 18 }}>{data.limitations.map(item => <li key={item}>{item}</li>)}</ul></Card>
    </div></>
}
