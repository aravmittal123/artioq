import { ArrowLeft, PlayCircle } from 'lucide-react'
import React, { useEffect, useRef, useState } from 'react'
import { useQuery } from '../lib/api'
import { ago, label } from '../lib/format'
import { useDebounced } from '../lib/prefs'
import { Link, navigate, usePath, useSearch } from '../lib/router'
import { InboxItem } from '../lib/types'
import { CourierBadge, Journey, Offer, PolicyChecks, Thread, Timeline } from '../ui/case'
import { TelegramFacts } from '../ui/telegram'
import { CaseBadge, EmptyState, ErrorState, Freshness, LoadingSkeleton, PageHeader, SearchBox, Segments, StatusBadge } from '../ui/kit'
import { CourierActions, OperatorComposer, Overview, Ownership, useCase } from './case'
import { useWorkspace } from './shell'

const views = [['', 'All'], ['open', 'Open'], ['attention', 'Needs a person'], ['closed', 'Closed']] as const
const staffViews = [...views, ['telegram', 'Telegram']] as const
const decisions: Record<string, string> = { CONTINUE: 'Customer replied', CONFIRMED: 'Customer said yes', STOP_CONTACT: 'Customer opted out', human_request: 'Customer asked for a person' }

export default function Conversations() {
  const { base, guest } = useWorkspace()
  const selected = usePath().split('/')[3] ?? null
  const [params, set] = useSearch()
  const view = (params.get('view') ?? '') as typeof staffViews[number][0]
  const [words, setWords] = useState('')
  const term = useDebounced(words.trim(), 300)
  const [pages, setPages] = useState(1)
  useEffect(() => setPages(1), [view, term])
  const { data, error, loading, at, reload } = useQuery<{ items: InboxItem[]; has_more: boolean }>(`${base}/operations/inbox?${new URLSearchParams({ view, q: term, limit: String(Math.min(60, pages * 30)) })}`, { poll: 12_000 })
  const wide = useRef(window.matchMedia('(min-width: 861px)').matches)
  useEffect(() => { if (!selected && wide.current && data?.items[0]) navigate(`/app/conversations/${data.items[0].event_id}${location.search}`, { replace: true }) }, [data, selected])
  return <>
    <PageHeader title="Conversations" description="Follow each chat, take over when a customer needs you, and return control when you are done."><Freshness at={at} loading={loading} reload={reload} /></PageHeader>
    <div className="workspace" data-open={Boolean(selected)}>
      <section className="inbox" aria-label="Inbox"><div className="inbox-head"><SearchBox value={words} onChange={setWords} placeholder="Search AWB or brand" /><Segments name="Inbox view" value={view} options={guest ? views : staffViews} onChange={value => set({ view: value || null })} /></div>
        {data ? data.items.length ? <ul>{data.items.map(item => <li key={item.event_id}><Link to={`/app/conversations/${item.event_id}${location.search}`} aria-current={selected === item.event_id}>
          <span className="row between"><strong className="num clip">{item.awb}</strong><small className="muted">{ago(item.last_at)}</small></span>
          <p className="clip">{item.last_actor === 'customer' ? decisions[item.last_text ?? ''] ?? item.last_text : item.last_text ?? 'No messages yet'}</p>
          <span className="row"><CaseBadge {...item} />{item.channel === 'telegram' && <StatusBadge value="telegram" tone="info">Telegram test</StatusBadge>}{item.channel === 'web_test' && <StatusBadge value="web_test" tone="info">Web chat test</StatusBadge>}{item.attention && item.state !== 'HUMAN_OWNED' && <StatusBadge value="attention" tone="warn">Needs a person</StatusBadge>}<small className="muted">{label(item.language)}</small></span></Link></li>)}
          {data.has_more && pages < 2 && <li style={{ padding: 12 }}><button className="button compact" style={{ width: '100%' }} onClick={() => setPages(pages + 1)}>Show more</button></li>}</ul> : <EmptyState title="No conversations here">Try another view or search.</EmptyState>
          : error ? <ErrorState error={error} retry={reload} /> : <div style={{ padding: 14 }}><LoadingSkeleton rows={6} height={72} text="Loading conversations" /></div>}</section>
      {selected ? <Active key={selected} event={selected} /> : <div className="conversation"><EmptyState title="Choose a conversation" /></div>}
    </div></>
}

function Active({ event }: { event: string }) {
  const { guest } = useWorkspace()
  const { data: record, error, reload } = useCase(event)
  const body = useRef<HTMLDivElement>(null)
  const count = record?.messages.length
  useEffect(() => { body.current?.scrollTo({ top: body.current.scrollHeight }) }, [count])
  if (!record) return <div className="conversation" style={{ padding: 20 }}>{error ? <ErrorState error={error} retry={reload} /> : <LoadingSkeleton rows={6} height={48} text="Loading conversation" />}</div>
  return <><section className="conversation" aria-label={'Conversation for ' + record.awb}>
    <div className="conversation-head"><div className="row"><Link className="button icon compact quiet back" to="/app/conversations" aria-label="Back to the inbox"><ArrowLeft size={18} aria-hidden /></Link><div><h2 className="num">{record.awb}</h2><p className="small muted">{record.brand} · {label(record.reason)}</p></div></div>
      <div className="row">{record.telegram && <StatusBadge value="telegram" tone="info">Telegram test</StatusBadge>}{record.web_test && <StatusBadge value="web_test" tone="info">Web chat test</StatusBadge>}<CaseBadge state={record.state} uncertain={record.uncertain} optedOut={record.opted_out} /><Ownership record={record} /></div></div>
    <div className="conversation-body" ref={body} tabIndex={0} role="log" aria-label="Messages">{record.messages.length ? <Thread messages={record.messages} /> : <p className="muted">{record.telegram?.status === 'waiting' ? 'Waiting for the tester to open the private link and press Start.' : 'No messages yet.'}</p>}</div>
    <div className="conversation-foot">{record.owner === 'HUMAN' ? <OperatorComposer record={record} /> : <div className="row between"><p className="small muted">{record.opted_out ? 'The customer opted out, so nobody can message them.' : record.state === 'RESOLVED' ? 'This case is resolved.' : 'Automation is replying. Take over to write yourself.'}</p>
      {guest && !record.opted_out && <Link className="button compact" to={'/app/demo?case=' + event}><PlayCircle size={14} aria-hidden />Reply as the customer</Link>}</div>}</div></section>
    <aside className="context" aria-label="Recovery context"><div><CourierBadge courier={record.courier} /></div><Journey stages={record.stages} courier={record.courier} />{record.telegram && <TelegramFacts telegram={record.telegram} />}<div className="stack-small"><Offer record={record} /><CourierActions record={record} /></div><div><h3>Policy checks</h3><PolicyChecks checks={record.checks} /></div><div><h3>Shipment</h3><Overview record={record} /></div><div><h3>Timeline</h3><Timeline events={record.timeline} /></div></aside></>
}
