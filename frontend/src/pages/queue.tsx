import { X } from 'lucide-react'
import React, { useEffect, useState } from 'react'
import { useQuery } from '../lib/api'
import { at, label, number } from '../lib/format'
import { useDebounced } from '../lib/prefs'
import { useSearch } from '../lib/router'
import { Row } from '../lib/types'
import { Card, Drawer, EmptyState, ErrorState, Freshness, LoadingSkeleton, PageHeader, SearchBox, CaseBadge, StatusBadge, Tabs } from '../ui/kit'
import { CaseView } from './case'
import { useWorkspace } from './shell'

const views = [['', 'All'], ['new', 'New'], ['simulated', 'Simulated only'], ['awaiting', 'Awaiting reply'], ['attention', 'Needs attention'], ['verified', 'Verified recovery'], ['closed', 'Closed']] as const
const reasons = ['CUSTOMER_NOT_REACHABLE', 'ADDRESS_ISSUE', 'FUTURE_DELIVERY_REQUESTED', 'CUSTOMER_REFUSED', 'COD_NOT_READY']
const size = 25
const filters = ['q', 'view', 'reason', 'language', 'owner', 'from_date', 'to_date', 'sort'] as const

function next(row: Row) {
  if (row.state === 'NEW') return 'Contact the customer'
  if (row.owner === 'HUMAN') return 'Operator reply'
  if (row.uncertain) return 'Read the courier record'
  if (row.attention) return 'Take over'
  if (row.simulated) return 'Contact the customer'
  return ({ CONTACTED: 'Wait for a reply', COLLECTING: 'Wait for details', AWAITING_CONFIRMATION: 'Wait for a clear yes', RESOLVED: 'None', OPTED_OUT: 'None, contact ended' } as Record<string, string>)[row.state] ?? 'None'
}

export default function Queue() {
  const { base } = useWorkspace()
  const [params, set] = useSearch()
  const [words, setWords] = useState(params.get('q') ?? '')
  const settled = useDebounced(words, 300)
  useEffect(() => { if (settled !== (params.get('q') ?? '')) set({ q: settled.trim() || null, offset: null }) }, [settled])
  const offset = Math.max(0, Number(params.get('offset')) || 0)
  const query = new URLSearchParams({ limit: String(size), offset: String(offset) })
  for (const key of filters) if (params.get(key)) query.set(key, params.get(key)!)
  const { data, error, loading, at: updated, reload } = useQuery<{ total: number; items: Row[] }>(`${base}/operations/queue?${query}`, { poll: 20_000 })
  const [last, setLast] = useState(data)
  useEffect(() => { if (data) setLast(data) }, [data])
  const shown = data ?? (loading ? last : undefined)
  const selected = params.get('case')
  const change = (key: string) => (event: { target: { value: string } }) => set({ [key]: event.target.value || null, offset: null })
  const active = filters.filter(key => params.get(key)).length
  const open = (row: Row) => set({ case: row.event_id }, true)
  return <>
    <PageHeader title="NDR queue" description="Every failed delivery and what happens next."><Freshness at={updated} loading={loading} reload={reload} /></PageHeader>
    <Card flush>
      <div style={{ padding: '4px 8px 0', borderBottom: '1px solid var(--border)' }}><Tabs name="Queue view" value={(params.get('view') ?? '') as typeof views[number][0]} options={views} onChange={value => set({ view: value || null, offset: null })} /></div>
      <div className="filters">
        <div className="field">Search<SearchBox value={words} onChange={setWords} placeholder="AWB or brand" /></div>
        <label className="field">Failure reason<select value={params.get('reason') ?? ''} onChange={change('reason')}><option value="">All reasons</option>{reasons.map(value => <option key={value} value={value}>{label(value)}</option>)}</select></label>
        <label className="field">Language<select value={params.get('language') ?? ''} onChange={change('language')}><option value="">All languages</option>{['en', 'hi', 'hinglish', 'ta'].map(value => <option key={value} value={value}>{label(value)}</option>)}</select></label>
        <label className="field">From<input type="date" value={params.get('from_date') ?? ''} max={params.get('to_date') ?? undefined} onChange={change('from_date')} /></label>
        <label className="field">To<input type="date" value={params.get('to_date') ?? ''} min={params.get('from_date') ?? undefined} onChange={change('to_date')} /></label>
      </div>
      {error && !shown ? <ErrorState error={error} retry={reload} /> : !shown ? <div className="card-body"><LoadingSkeleton rows={9} height={44} text="Loading the queue" /></div> : !shown.items.length
        ? <EmptyState title="No shipments match" action={active ? <button className="button" onClick={() => { setWords(''); set(Object.fromEntries([...filters, 'offset'].map(key => [key, null]))) }}>Clear filters</button> : undefined}>{active ? 'Try fewer filters or a wider date range.' : 'Failed deliveries appear here after the next courier sync.'}</EmptyState>
        : <div aria-busy={!data}>
          <div className="table-scroll queue-table"><table className="table clickable"><thead><tr><th>Shipment</th><th>Failure reason</th><th>Recovery status</th><th>In control</th><th>Next step</th><th>Language</th><th>Failed at (IST)</th></tr></thead>
            <tbody>{shown.items.map(row => <tr key={row.event_id} aria-selected={selected === row.event_id} onClick={() => open(row)}>
              <td><button className="text-button num" onClick={event => { event.stopPropagation(); open(row) }}>{row.awb}</button><div className="small muted">{row.brand ?? 'No brand'}</div></td><td>{label(row.reason)}<div className="small muted">Attempt {row.attempt}</div></td>
              <td><CaseBadge {...row} /></td><td>{row.owner === 'HUMAN' ? <StatusBadge value="HUMAN" /> : row.attention ? <StatusBadge value="HUMAN">Person requested</StatusBadge> : row.owner ? 'Automation' : 'Not started'}</td>
              <td>{next(row)}</td><td>{row.language ? label(row.language) : '—'}</td><td className="num" style={{ whiteSpace: 'nowrap' }}>{at(row.occurred_at)}</td></tr>)}</tbody></table></div>
          <div className="queue-cards">{shown.items.map(row => <button key={row.event_id} onClick={() => open(row)}><span className="row between"><strong className="num">{row.awb}</strong><CaseBadge {...row} /></span><span>{label(row.reason)} · {row.brand ?? 'No brand'}</span><span className="small muted">{next(row)} · {at(row.occurred_at)}</span></button>)}</div>
        </div>}
      {shown && shown.total > 0 && <div className="pager"><span className="num">{number(offset + 1)} to {number(Math.min(offset + size, shown.total))} of {number(shown.total)}</span>
        <div className="row"><label className="row"><span className="sr-only">Sort</span><select className="input" style={{ width: 'auto' }} value={params.get('sort') ?? 'newest'} onChange={change('sort')}><option value="newest">Newest first</option><option value="oldest">Oldest first</option></select></label>
          <button className="button compact" disabled={!offset} onClick={() => set({ offset: offset > size ? String(offset - size) : null })}>Previous</button><button className="button compact" disabled={offset + size >= shown.total} onClick={() => set({ offset: String(offset + size) })}>Next</button></div></div>}
    </Card>
    <Drawer open={Boolean(selected)} onClose={() => set({ case: null })} name="Shipment details"><div className="drawer-head"><strong>Shipment details</strong><button className="button icon compact quiet" onClick={() => set({ case: null })} aria-label="Close"><X size={18} aria-hidden /></button></div>
      <div className="drawer-body">{selected && <CaseView key={selected} event={selected} />}</div></Drawer>
  </>
}
