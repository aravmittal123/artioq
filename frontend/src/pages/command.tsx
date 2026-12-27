import { AlertTriangle, ArrowRight, CircleHelp, Clock, FlaskConical, Hand, Inbox, MessageCircle } from 'lucide-react'
import React from 'react'
import { useQuery } from '../lib/api'
import { ago, day, duration, label, number, paise, rupees, today } from '../lib/format'
import { Link, navigate, useSearch } from '../lib/router'
import { JourneyEvent, Report, Totals } from '../lib/types'
import { describe } from '../ui/case'
import { BarList, ChartCard, Funnel, TrendChart } from '../ui/charts'
import { Card, EmptyState, ErrorState, Freshness, LoadingSkeleton, PageHeader, Segments, Tooltip } from '../ui/kit'
import { useWorkspace } from './shell'

export const ranges = [['7', '7 days'], ['14', '14 days'], ['30', '30 days'], ['', 'All time']] as const
export function useRange() {
  const [params, set] = useSearch()
  const value = params.get('range') ?? '14'
  const range = ranges.some(([key]) => key === value) ? value : value === 'all' ? '' : '14'
  const dates = range ? { from_date: today(1 - Number(range)), to_date: today() } : null
  return { range, dates, setRange: (next: string) => set({ range: next || 'all' }) }
}
export const rangeQuery = (dates: { from_date: string; to_date: string } | null) => dates ? '?' + new URLSearchParams(dates) : ''

export function dailyPoints(report: Report, range: string) {
  // Days without a failed delivery are real zeros, so the line must include them.
  const known = new Map(report.days.map(item => [item.day, item]))
  const length = range ? Number(range) : 0
  const days = length ? Array.from({ length }, (_, index) => today(index + 1 - length)) : report.days.map(item => item.day)
  return days.map(value => { const item = known.get(value); return { label: day(value), values: { events: item?.events ?? 0, contacted: item?.contacted ?? 0, verified: item?.verified ?? 0 } } })
}
export const trendSeries = [{ key: 'events', label: 'Failed deliveries', color: 'var(--chart-2)' }, { key: 'contacted', label: 'Customers contacted', color: 'var(--chart-3)' }, { key: 'verified', label: 'Verified recovery changes', color: 'var(--chart-1)' }]

const outcomeOrder = ['reattempt', 'address', 'payment-mode', 'rto', 'opted_out', 'human_review', 'pending_verification', 'in_progress', 'simulated_only', 'not_contacted']
const outcomeView: Record<string, string> = { human_review: 'attention', in_progress: 'awaiting', simulated_only: 'simulated', not_contacted: 'new' }

function Metric({ name, value, definition, note, lead }: { name: string; value: string | null; definition: string; note?: React.ReactNode; lead?: boolean }) {
  return <div className="metric" data-lead={lead}><dt>{name}<Tooltip text={definition} /></dt><dd data-empty={value === null}>{value ?? 'No data'}</dd>{note && <dd className="note">{note}</dd>}</div>
}

export default function CommandCenter() {
  const { base, guest } = useWorkspace()
  const { range, dates, setRange } = useRange()
  const query = useQuery<Report>(`${base}/operations/analytics${rangeQuery(dates)}`, { poll: 30_000 })
  const activity = useQuery<(JourneyEvent & { awb: string; event_id: string; source: string | null; status: string | null; owner: string | null; simulated: boolean })[]>(`${base}/operations/activity?limit=9`, { poll: 20_000 })
  const report = query.data
  const queue = (values: Record<string, string>) => navigate('/app/queue?' + new URLSearchParams({ ...values, ...(dates ?? {}) }))
  const change = (key: keyof Totals, unit = '') => {
    const now = report?.totals[key], before = report?.previous?.[key]
    if (typeof now !== 'number' || typeof before !== 'number') return undefined
    const difference = Math.round((now - before) * 10) / 10
    return difference === 0 ? `Same as the previous ${range} days` : `${difference > 0 ? 'Up' : 'Down'} ${number(Math.abs(difference))}${unit} on the previous ${range} days`
  }
  const head = <PageHeader title="Recovery command center" description="Failed deliveries by the day the attempt was made, in Indian time.">
    <Segments name="Date range" value={range} options={ranges} onChange={setRange} /><Freshness at={query.at} loading={query.loading} reload={() => { query.reload(); activity.reload() }} /></PageHeader>
  if (!report) return <>{head}{query.error ? <Card><ErrorState error={query.error} retry={query.reload} /></Card> : <LoadingSkeleton rows={4} height={130} text="Loading recovery metrics" />}</>
  const { totals, now } = report
  const outcomes = outcomeOrder.map(key => ({ key, label: label(key), value: report.outcomes[key] ?? 0, onSelect: outcomeView[key] ? () => queue({ view: outcomeView[key] }) : undefined })).filter(item => item.value)
  const insights = [
    { Icon: Hand, name: 'Need a person', value: now.review, to: '/app/queue?view=attention' }, { Icon: CircleHelp, name: 'Courier changes still being checked', value: now.uncertain, to: '/app/queue?view=awaiting' },
    { Icon: Clock, name: 'Overdue reminders', value: now.overdue, to: '/app/queue?view=awaiting' }, { Icon: MessageCircle, name: 'Waiting for the customer', value: now.awaiting_reply, to: '/app/queue?view=awaiting' },
    { Icon: FlaskConical, name: 'Simulated message only, not sent', value: now.simulated, to: '/app/queue?view=simulated' }, { Icon: Inbox, name: 'No message yet', value: now.not_contacted, to: '/app/queue?view=new' },
  ]
  const urgent = insights.filter(item => item.value)
  return <>{head}
    {query.error && <Card><ErrorState error={query.error} retry={query.reload} /></Card>}
    {guest && <nav className="tour" aria-label="Suggested evaluation steps"><Link to="/app/demo"><b>1</b>Play a customer</Link><Link to="/app/queue"><b>2</b>Open a shipment</Link><Link to="/app/conversations"><b>3</b>Take over a chat</Link><Link to="/app/voice"><b>4</b>Simulate a call</Link><Link to="/app/evaluation"><b>5</b>Check the evidence</Link></nav>}
    <dl className="metrics">
      <Metric lead name="Rescue rate" value={totals.rescue_rate === null ? null : `${totals.rescue_rate}%`} note={change('rescue_rate', ' points') ?? (totals.contacted ? `${number(totals.rescued)} of ${number(totals.contacted)} contacted` : 'No customer contacted yet')} definition="Rescued parcels divided by contacted parcels. Simulated messages do not count as contact." />
      <Metric name="Rescued" value={number(totals.rescued)} note={change('rescued')} definition="Parcels where the courier’s own record shows a new slot, address or payment change. It does not mean the parcel was delivered. Returns are not counted." />
      <Metric name="Resolved" value={number(totals.resolved)} note="Includes confirmed returns" definition="Parcels with any verified courier change, including a return the customer confirmed." />
      <Metric name="Contacted" value={number(totals.contacted)} note={totals.simulated ? `${number(totals.simulated)} more simulated, not sent` : `of ${number(totals.shipments)} parcels`} definition="Distinct parcels where the customer replied in chat or answered a genuine call. Simulated messages are not counted." />
      <Metric name="Need a person" value={number(totals.attention)} definition="Parcels owned by an operator, flagged for review, or where the customer asked for a person." note={totals.attention ? <Link to="/app/queue?view=attention">Open these cases</Link> : 'Nothing waiting'} />
      <Metric name="Failed deliveries" value={number(totals.events)} note={change('events')} definition="NDR events read from the courier since the first sync, including any the courier has closed since. One parcel can fail more than once." />
      <Metric name="Affected parcels" value={number(totals.shipments)} definition="Distinct shipments with at least one failed delivery in this range." />
      <Metric name="Median time to resolve" value={totals.median_minutes === null ? null : duration(totals.median_minutes)} definition="From the customer’s first reply, or the first answered call, to the verified courier change. Half of resolved cases were faster." />
      <Metric name="Verified courier updates" value={number(totals.verified_updates)} definition="Changes Artioq sent and then confirmed by reading the courier’s record." />
      <Metric name="Cost per rescue" value={totals.cost_per_rescue_paise === null ? null : paise(totals.cost_per_rescue_paise)} note={totals.cost_per_rescue_paise === null ? 'No paid call has been made' : undefined} definition="Settled cost of genuine calls divided by rescued parcels. Hosting is not included." />
    </dl>
    <div className="grid">
      <ChartCard className="eight" title="Recovery trend" description="Each line counts the parcels that failed on that day." empty={!totals.events} table={{ head: ['Day', ...trendSeries.map(item => item.label)], rows: dailyPoints(report, range).map(item => [item.label, item.values.events, item.values.contacted, item.values.verified]) }}>
        <TrendChart name="Recovery trend by day" series={trendSeries} points={dailyPoints(report, range)} /></ChartCard>
      <Card className="four" title="What needs attention" description="Failed deliveries right now, for any date.">
        {urgent.length ? <ul className="insights">{urgent.map(({ Icon, name, value, to }) => <li key={name}><Link to={to}><Icon size={17} aria-hidden /><span>{name}</span><b className="num">{number(value)}</b></Link></li>)}</ul>
          : <EmptyState title="Nothing is waiting">New cases will appear here.</EmptyState>}
        {report.synced_at && <p className="small muted">Last courier sync {ago(report.synced_at)}.</p>}</Card>
      <ChartCard className="seven" title="Recovery funnel" description="Distinct parcels. Each step includes only parcels that passed the one before. First messages include simulated ones, which are not sent." empty={!totals.shipments} table={{ head: ['Step', 'Parcels'], rows: [['Received', totals.shipments], ['First message written', totals.messaged], ['Contacted', totals.contacted], ['Confirmed', totals.confirmed], ['Verified', totals.verified]] }}>
        <Funnel steps={[{ key: 'r', label: 'Received', value: totals.shipments, hint: 'Parcels with a failed delivery' }, { key: 'm', label: 'First message', value: totals.messaged, hint: 'A message was written, including simulated ones that were not sent' }, { key: 'c', label: 'Contacted', value: totals.contacted, hint: 'The customer replied or answered a genuine call' }, { key: 'y', label: 'Confirmed', value: totals.confirmed, hint: 'An explicit yes to one offer' }, { key: 'v', label: 'Verified at courier', value: totals.verified, hint: 'The courier record matched' }]} /></ChartCard>
      <ChartCard className="five" title="Why deliveries failed" description="Failed deliveries by courier reason." empty={!report.reasons.length} table={{ head: ['Reason', 'Failed deliveries', 'Parcels', 'Rescued'], rows: report.reasons.map(item => [label(item.name), item.events, item.shipments, item.rescued]) }}>
        <BarList name="Failure reasons" unit="failed deliveries" total={totals.events} items={report.reasons.map(item => ({ key: item.name, label: label(item.name), value: item.events, note: `${item.rescued} of ${item.shipments} parcels rescued`, onSelect: () => queue({ reason: item.name }) }))} /></ChartCard>
      <ChartCard className="seven" title="Where each case stands" description="Every failed delivery is counted once, by its final or current outcome." empty={!outcomes.length} table={{ head: ['Outcome', 'Failed deliveries'], rows: outcomes.map(item => [item.label, item.value]) }}>
        <BarList name="Outcomes" unit="failed deliveries" total={totals.events} items={outcomes} /></ChartCard>
      <Card className="five" title="Live activity" description={guest ? 'Synthetic history and your own actions.' : 'Saved recovery events, newest first.'} actions={<Link className="button compact quiet" to="/app/queue">Queue<ArrowRight size={14} aria-hidden /></Link>}>
        {activity.data?.length ? <ul className="feed">{activity.data.map((item, index) => { const { title, tone, Icon } = describe({ type: item.type, source: item.source, data: { status: item.status, owner: item.owner } })
          return <li key={item.at + index}><span className="timeline-icon" data-tone={tone}><Icon size={14} aria-hidden /></span><span>{title}<br /><Link className="small muted" to={'/app/queue?case=' + item.event_id}>{item.awb}</Link></span><small>{ago(item.at)}</small></li> })}</ul>
          : activity.error ? <ErrorState error={activity.error} retry={activity.reload} /> : activity.data ? <EmptyState title="No activity yet" /> : <LoadingSkeleton rows={5} />}</Card>
      <Card title="Potential return cost avoided" description="An estimate, not a measured saving.">
        <div className="row" style={{ gap: 24 }}><p style={{ fontSize: 27, fontWeight: 600 }} className="num">{report.potential_savings_rupees ? report.potential_savings_rupees.map(rupees).join(' to ') : 'No data'}</p>
          <p className="muted small" style={{ flex: '1 1 340px' }}><AlertTriangle size={14} style={{ verticalAlign: -2, marginRight: 6 }} aria-hidden />Assumes each of the {number(totals.rescued)} rescued parcels would otherwise have been returned at ₹150 to ₹200, the range in the competition brief. Final delivery has not been observed.</p></div></Card>
    </div></>
}
