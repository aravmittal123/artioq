import { Download } from 'lucide-react'
import React from 'react'
import { useQuery } from '../lib/api'
import { duration, label, number, percent, rupees } from '../lib/format'
import { navigate } from '../lib/router'
import { Group, Report } from '../lib/types'
import { BarList, ChartCard, DataTable, ShareBar, TrendChart } from '../ui/charts'
import { Card, EmptyState, ErrorState, Freshness, LoadingSkeleton, PageHeader, Segments } from '../ui/kit'
import { dailyPoints, rangeQuery, ranges, trendSeries, useRange } from './command'
import { useWorkspace } from './shell'

const languageColors: Record<string, string> = { en: 'var(--chart-1)', hi: 'var(--chart-2)', hinglish: 'var(--chart-3)', ta: 'var(--chart-4)', unknown: 'var(--chart-off)' }
const cell = (value: string | number) => { const text = String(value); return /^[=+\-@\t\r]/.test(text) ? `"'${text.replace(/"/g, '""')}"` : `"${text.replace(/"/g, '""')}"` }

/** Totals only. No shipment, message or customer detail leaves the page. */
function exportCsv(report: Report, range: string) {
  const rows: (string | number)[][] = [['Section', 'Name', 'Failed deliveries', 'Parcels', 'Simulated message only', 'Contacted', 'Rescued', 'Need a person']]
  const add = (section: string, items: Group[]) => items.forEach(item => rows.push([section, section === 'Brand' ? item.name : label(item.name), item.events, item.shipments, item.simulated, item.contacted, item.rescued, item.attention]))
  add('Reason', report.reasons); add('Brand', report.brands); add('Language', report.languages)
  rows.push([], ['Day', 'Failed deliveries', 'Customers contacted', 'Verified changes'], ...report.days.map(item => [item.day, item.events, item.contacted, item.verified]))
  const url = URL.createObjectURL(new Blob(['\ufeff' + rows.map(row => row.map(cell).join(',')).join('\r\n')], { type: 'text/csv' }))
  const link = Object.assign(document.createElement('a'), { href: url, download: `artioq-analytics-${range || 'all'}.csv` })
  link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export default function Analytics() {
  const { base } = useWorkspace()
  const { range, dates, setRange } = useRange()
  const { data: report, error, loading, at, reload } = useQuery<Report>(`${base}/operations/analytics${rangeQuery(dates)}`, { poll: 60_000 })
  const head = <PageHeader title="Analytics" description="Which failures, brands and languages recover well, and where people step in."><Segments name="Date range" value={range} options={ranges} onChange={setRange} />
    <button className="button" disabled={!report?.totals.events} onClick={() => report && exportCsv(report, range)}><Download size={15} aria-hidden />Export totals</button><Freshness at={at} loading={loading} reload={reload} /></PageHeader>
  if (!report) return <>{head}{error ? <Card><ErrorState error={error} retry={reload} /></Card> : <LoadingSkeleton rows={4} height={150} text="Loading analytics" />}</>
  const { totals } = report
  if (!totals.events) return <>{head}<Card><EmptyState title="No failed deliveries in this range" action={<button className="button" onClick={() => setRange('')}>Show all time</button>}>Choose a wider date range.</EmptyState></Card></>
  const table = (items: Group[], translate = true) => ({ head: ['Name', 'Failed deliveries', 'Parcels', 'Simulated message only', 'Contacted', 'Rescued', 'Rescue rate', 'Need a person'], rows: items.map(item => [translate ? label(item.name) : item.name, item.events, item.shipments, item.simulated, item.contacted, item.rescued, percent(item.rescued, item.contacted), item.attention]) })
  const brands = [...report.brands].sort((a, b) => b.rescued / (b.contacted || 1) - a.rescued / (a.contacted || 1))
  return <>{head}<div className="grid">
    <ChartCard title="Outcomes over time" description="Parcels by the day the delivery failed. Recent days are lower because those cases are still open." table={{ head: ['Day', ...trendSeries.map(item => item.label)], rows: dailyPoints(report, range).map(item => [item.label, item.values.events, item.values.contacted, item.values.verified]) }}><TrendChart name="Outcomes by day" series={trendSeries} points={dailyPoints(report, range)} /></ChartCard>
    <ChartCard className="six" title="Rescue rate by brand" description="Rescued parcels as a share of contacted parcels. Simulated messages do not count as contact." table={table(report.brands, false)}><BarList name="Rescue rate by brand" unit="contacted parcels rescued" total={1} scale="share" items={brands.map(item => ({ key: item.name, label: item.name, value: item.contacted ? item.rescued / item.contacted : 0, shown: [percent(item.rescued, item.contacted), `${item.rescued} of ${item.contacted}`], note: `${item.rescued} of ${item.contacted} contacted parcels`, onSelect: () => navigate('/app/queue?q=' + encodeURIComponent(item.name)) }))} /></ChartCard>
    <ChartCard className="six" title="Customer language" description="The language of each conversation. Unknown means no conversation has started." table={table(report.languages)}><ShareBar name="Languages" items={['en', 'hi', 'hinglish', 'ta', 'unknown'].map(key => ({ key, label: label(key), value: report.languages.find(item => item.name === key)?.events ?? 0, color: languageColors[key] })).filter(item => item.value)} /></ChartCard>
    <Card title="Failure reasons compared" description="Which problems customers can fix themselves." flush><DataTable {...table(report.reasons)} /></Card>
    <Card className="six" title="Speed and people"><dl className="facts"><div><dt>Median time from first reply to verified change</dt><dd className="num">{totals.median_minutes === null ? 'No data' : duration(totals.median_minutes)}</dd></div><div><dt>Parcels that needed a person</dt><dd className="num">{number(totals.attention)} ({percent(totals.attention, totals.shipments)} of parcels)</dd></div><div><dt>Customers who replied</dt><dd className="num">{number(totals.responded)} ({percent(totals.responded, totals.shipments)} of parcels)</dd></div><div><dt>Replies that led to a yes</dt><dd className="num">{percent(totals.confirmed, totals.responded)}</dd></div></dl></Card>
    <Card className="six" title="Potential return cost avoided" description="An estimate, not a measured saving."><p style={{ fontSize: 26, fontWeight: 600 }} className="num">{report.potential_savings_rupees?.map(rupees).join(' to ') ?? 'No data'}</p><p className="muted small" style={{ marginTop: 6 }}>{number(totals.rescued)} rescued parcels × ₹150 to ₹200 for each return, from the competition brief. It assumes every rescued parcel is delivered, which Artioq has not observed.</p></Card>
  </div></>
}
