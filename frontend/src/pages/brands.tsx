import React, { useEffect, useState } from 'react'
import { request, useQuery } from '../lib/api'
import { label, number } from '../lib/format'
import { Brand, Policy } from '../lib/types'
import { Card, EmptyState, ErrorState, LoadingSkeleton, Notice, PageHeader, useAction } from '../ui/kit'
import { useWorkspace } from './shell'

const languages = ['en', 'hi', 'hinglish', 'ta'], actions = ['reattempt', 'address', 'payment-mode', 'rto']

export default function Brands() {
  const { base, guest, role } = useWorkspace()
  const { data, error, reload } = useQuery<Brand[]>(base + '/operations/brands')
  const editable = role !== 'operator'
  return <><PageHeader title="Brand policies" description="What Artioq may say and change for each brand. The rules are checked again just before every courier change." />
    {guest && <Notice>Changes here affect only your demo workspace. Try removing “Address correction”, then play the wrong address scenario for Nilgiri Home.</Notice>}{!editable && <Notice>Only an administrator can change these.</Notice>}
    {error && !data ? <Card><ErrorState error={error} retry={reload} /></Card> : !data ? <LoadingSkeleton rows={3} height={150} /> : data.length ? <div className="grid">{data.map(brand => <PolicyCard key={brand.id} brand={brand} editable={editable} reload={reload} />)}</div>
      : <Card><EmptyState title="No brands yet">Brands appear when the first failed deliveries are synchronized.</EmptyState></Card>}</>
}

function PolicyCard({ brand, editable, reload }: { brand: Brand; editable: boolean; reload: () => void }) {
  const { base } = useWorkspace()
  const [draft, setDraft] = useState<Policy>(brand.policy)
  const { busy, run } = useAction()
  useEffect(() => setDraft(brand.policy), [brand.policy.version])
  const toggle = (key: 'languages' | 'actions', value: string) => setDraft({ ...draft, [key]: draft[key].includes(value) ? draft[key].filter(item => item !== value) : [...draft[key], value] })
  const same = (a: Policy, b: Policy) => a.tone === b.tone && a.allow_voice === b.allow_voice && a.default_language === b.default_language && [...a.languages].sort().join() === [...b.languages].sort().join() && [...a.actions].sort().join() === [...b.actions].sort().join()
  const problem = !draft.languages.includes(draft.default_language) ? 'The main language must be one of the allowed languages.' : ''
  return <Card className="six" title={brand.name} description={`${number(brand.shipments)} parcels · policy version ${brand.policy.version}`}>
    <form className="stack" onSubmit={event => { event.preventDefault(); run(async () => { await request(`${base}/brands/${brand.id}/policy`, { body: draft }); reload() }, `${brand.name} was updated.`) }}><fieldset disabled={!editable || busy} className="stack">
      <fieldset><legend>Changes customers may ask for</legend><div className="policy-choice">{actions.map(item => <label key={item}><input type="checkbox" checked={draft.actions.includes(item)} onChange={() => toggle('actions', item)} />{label(item)}</label>)}</div></fieldset>
      <fieldset><legend>Languages</legend><div className="policy-choice">{languages.map(item => <label key={item}><input type="checkbox" checked={draft.languages.includes(item)} onChange={() => toggle('languages', item)} />{label(item)}</label>)}</div></fieldset>
      <div className="row" style={{ alignItems: 'flex-end', gap: 14 }}><label className="field">Main language<select value={draft.default_language} onChange={event => setDraft({ ...draft, default_language: event.target.value })}>{languages.map(item => <option key={item} value={item}>{label(item)}</option>)}</select></label>
        <label className="field">Tone<select value={draft.tone} onChange={event => setDraft({ ...draft, tone: event.target.value })}><option value="professional">Professional</option><option value="concise">Concise</option></select></label>
        <div className="policy-choice" style={{ paddingBottom: 5 }}><label><input type="checkbox" checked={draft.allow_voice} onChange={() => setDraft({ ...draft, allow_voice: !draft.allow_voice })} />Allow voice calls</label></div></div>
      {problem && <Notice tone="bad">{problem}</Notice>}
      {editable && <div className="row"><button className="button primary" disabled={same(draft, brand.policy) || Boolean(problem)}>Save policy</button><button type="button" className="button" disabled={same(draft, brand.policy)} onClick={() => setDraft(brand.policy)}>Undo changes</button></div>}</fieldset></form></Card>
}
