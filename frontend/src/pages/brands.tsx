import { CalendarClock, Check, ChevronDown, CreditCard, MapPin, Phone, Undo2 } from 'lucide-react'
import React, { useEffect, useId, useRef, useState } from 'react'
import { ApiError, put, request, useQuery } from '../lib/api'
import { label, number } from '../lib/format'
import { Brand, Policy } from '../lib/types'
import { Card, EmptyState, ErrorState, LoadingSkeleton, Notice, PageHeader, Segments, StatusBadge, useAction } from '../ui/kit'
import { useWorkspace } from './shell'

const languages = ['en', 'hi', 'hinglish', 'ta']
const actions = [
  { key: 'reattempt', noun: 'a new delivery slot', help: 'Pick another day or time.', icon: CalendarClock },
  { key: 'address', noun: 'an address correction', help: 'Fix a wrong or incomplete address.', icon: MapPin },
  { key: 'payment-mode', noun: 'a switch to prepaid', help: 'Pay online instead of cash at the door.', icon: CreditCard },
  { key: 'rto', noun: 'a return to sender', help: 'Refuse the parcel and send it back.', icon: Undo2 },
]
const tones = [['professional', 'Professional'], ['concise', 'Concise']] as const

const join = (items: string[], word: string) => items.length < 2 ? items.join('') : `${items.slice(0, -1).join(', ')} ${word} ${items[items.length - 1]}`

/** The whole policy in plain sentences, in a fixed order so two versions can be compared line by line. */
function describe(policy: Policy) {
  const on = actions.filter(item => policy.actions.includes(item.key)).map(item => item.noun)
  const off = actions.filter(item => !policy.actions.includes(item.key)).map(item => item.noun)
  const spoken = languages.filter(item => policy.languages.includes(item)).map(label)
  const main = label(policy.default_language)
  return [
    !off.length ? 'Customers can ask for any change.' : !on.length ? 'Customers cannot ask for any change.'
      : off.length === 1 ? `Customers can ask for any change except ${off[0]}.` : `Customers can only ask for ${join(on, 'or')}.`,
    !spoken.length ? 'No reply language is chosen.' : spoken.length === 1 ? `Replies only in ${spoken[0]}.`
      : `Replies in ${spoken.length === languages.length ? 'all four languages' : join(spoken, 'and')}${policy.languages.includes(policy.default_language) ? `, mainly ${main}` : ''}.`,
    policy.tone === 'concise' ? 'Concise tone.' : 'Professional tone.',
    policy.allow_voice ? 'Voice calls allowed.' : 'No voice calls.',
  ]
}

/** What saving would change, named with the same words as the controls. */
function changes(draft: Policy, saved: Policy) {
  const flips = (key: 'actions' | 'languages', all: string[]) => all.filter(item => draft[key].includes(item) !== saved[key].includes(item)).map(item => `${label(item)} ${draft[key].includes(item) ? 'on' : 'off'}`)
  return [
    ...flips('actions', actions.map(item => item.key)),
    ...(draft.allow_voice !== saved.allow_voice ? [`Voice calls ${draft.allow_voice ? 'on' : 'off'}`] : []),
    ...flips('languages', languages),
    ...(draft.default_language !== saved.default_language ? [`Main language ${label(draft.default_language)}`] : []),
    ...(draft.tone !== saved.tone ? [`${label(draft.tone)} tone`] : []),
  ]
}

export default function Brands() {
  const { base, guest, role } = useWorkspace()
  const path = base + '/operations/brands'
  const { data, error, reload } = useQuery<Brand[]>(path)
  const [open, setOpen] = useState('')
  const editable = role !== 'operator'
  const saved = (id: string, policy: Policy) => data && put(path, data.map(brand => brand.id === id ? { ...brand, policy } : brand))
  return <><PageHeader title="Brand policies" description={`What Artioq may do for each brand. ${editable ? 'Open a brand to change it.' : 'Open a brand to see its rules.'} The rules are checked again just before every courier change.`} />
    {guest && <Notice>Changes here affect only your demo workspace. Try turning off “Address correction” for Nilgiri Home, then play its wrong address scenario.</Notice>}{!editable && <Notice>Only an administrator can change these.</Notice>}
    {error && !data ? <Card><ErrorState error={error} retry={reload} /></Card> : !data ? <LoadingSkeleton rows={5} height={84} /> : data.length
      ? <ul className="policies">{data.map((brand, index) => <PolicyRow key={brand.id} brand={brand} index={index} editable={editable} open={open === brand.id} onToggle={() => setOpen(open === brand.id ? '' : brand.id)} onSaved={policy => saved(brand.id, policy)} reload={reload} />)}</ul>
      : <Card><EmptyState title="No brands yet">Brands appear when the first failed deliveries are synchronized.</EmptyState></Card>}</>
}

/** Closed content stays mounted, so unsaved edits survive, but it cannot be focused or read out. */
function Fold({ id, open, children }: { id: string; open: boolean; children: React.ReactNode }) {
  return <div className="fold" id={id} data-open={open} inert={!open}><div>{children}</div></div>
}

function Switch({ title, help, icon: Icon, checked, onChange }: { title: string; help: string; icon: typeof Phone; checked: boolean; onChange: () => void }) {
  const id = useId()
  return <label className="switch-row" data-on={checked}><span className="switch-icon"><Icon size={18} aria-hidden /></span>
    <span className="switch-text"><b id={id}>{title}</b><small id={id + 'help'}>{help}</small></span>
    <span className="switch-state" aria-hidden>{checked ? 'On' : 'Off'}</span><input type="checkbox" role="switch" className="switch" aria-labelledby={id} aria-describedby={id + 'help'} checked={checked} onChange={onChange} /></label>
}

function PolicyRow({ brand, index, editable, open, onToggle, onSaved, reload }: { brand: Brand; index: number; editable: boolean; open: boolean; onToggle: () => void; onSaved: (policy: Policy) => void; reload: () => void }) {
  const { base } = useWorkspace()
  const id = useId()
  const header = useRef<HTMLButtonElement>(null)
  const [draft, setDraft] = useState<Policy>(brand.policy)
  const [more, setMore] = useState(false)
  const [justSaved, setJustSaved] = useState(false)
  const { busy, run } = useAction()
  useEffect(() => setDraft(brand.policy), [brand.policy.version])
  const edit = (part: Partial<Policy>) => { setJustSaved(false); setDraft({ ...draft, ...part }) }
  const toggle = (key: 'languages' | 'actions', value: string) => edit({ [key]: draft[key].includes(value) ? draft[key].filter(item => item !== value) : [...draft[key], value] })
  const pending = changes(draft, brand.policy), dirty = pending.length > 0
  const before = describe(brand.policy)
  const problem = !draft.languages.includes(draft.default_language) ? `${label(draft.default_language)} is the main language, so it must stay on. Turn it back on or choose another main language.` : ''
  const locked = !editable || busy
  const save = () => run(async () => {
    try { onSaved(await request<Policy>(`${base}/brands/${brand.id}/policy`, { body: draft })) }
    catch (failure) {
      if (!(failure instanceof ApiError) || failure.status !== 409) throw failure
      reload()
      throw new ApiError(409, `${brand.name} was changed somewhere else. The latest rules are loading. Check them and make your change again.`)
    }
    setJustSaved(true)
    header.current?.focus({ preventScroll: true })
  }, `${brand.name} was updated.`)

  return <li className="card policy" data-open={open} data-dirty={dirty} style={{ '--i': Math.min(index, 8) } as React.CSSProperties}>
    <div className="policy-head"><div className="policy-name"><h2><button ref={header} type="button" aria-expanded={open} aria-controls={id} onClick={onToggle}>{brand.name}</button></h2><small>{number(brand.shipments)} parcels</small></div>
      <p className="policy-summary">{describe(draft).map((line, at) => <React.Fragment key={at}><span key={line} data-changed={line !== before[at]}>{line}</span> </React.Fragment>)}</p>
      <span className="policy-state">{dirty ? <StatusBadge value="unsaved" tone="warn">Not saved</StatusBadge> : justSaved && <StatusBadge value="saved" tone="good">Saved</StatusBadge>}</span>
      <span className="policy-open" aria-hidden><span>{open ? 'Close' : editable ? 'Change' : 'View'}</span><ChevronDown size={18} /></span></div>
    <Fold id={id} open={open}><form onSubmit={event => { event.preventDefault(); if (dirty && !problem && !locked) save() }}><div className="policy-body">
      <fieldset disabled={locked}><legend>Changes customers may ask for</legend><div className="switches">{actions.map(item => <Switch key={item.key} title={label(item.key)} help={item.help} icon={item.icon} checked={draft.actions.includes(item.key)} onChange={() => toggle('actions', item.key)} />)}</div></fieldset>
      <fieldset disabled={locked}><legend>Contact by phone</legend><div className="switches"><Switch title="Voice calls" help="Every other calling check still applies." icon={Phone} checked={draft.allow_voice} onChange={() => edit({ allow_voice: !draft.allow_voice })} /></div></fieldset>
      <div className="policy-more"><button type="button" className="text-button" aria-expanded={more} aria-controls={id + 'more'} onClick={() => setMore(!more)}><ChevronDown size={16} aria-hidden />Languages and tone</button>
        <Fold id={id + 'more'} open={more}><fieldset disabled={locked} className="policy-language">
          <fieldset><legend>Languages Artioq may reply in</legend><div className="chips">{languages.map(item => <label key={item} className="check-chip"><input type="checkbox" checked={draft.languages.includes(item)} onChange={() => toggle('languages', item)} /><Check size={15} aria-hidden />{label(item)}</label>)}</div></fieldset>
          <label className="field">Main language<select value={draft.default_language} onChange={event => edit({ default_language: event.target.value })}>{languages.filter(item => draft.languages.includes(item) || item === draft.default_language).map(item => <option key={item} value={item}>{label(item)}</option>)}</select><small>Used when the customer’s language is unknown or turned off.</small></label>
          <div className="field"><span>Tone</span><Segments name="Tone" value={draft.tone as 'professional' | 'concise'} options={tones} onChange={tone => edit({ tone })} /><small>Concise keeps the first message to one short question.</small></div>
        </fieldset></Fold></div>
      {problem && <Notice tone="bad">{problem}</Notice>}</div>
      <div className="policy-foot"><p role="status">{dirty ? <><b>Not saved yet.</b> {pending.join(', ')}.</> : <>{justSaved ? 'Saved.' : 'No unsaved changes.'} Policy version {brand.policy.version}.</>}</p>
        {editable && <div className="row" data-idle={!dirty}><button type="button" className="button" disabled={!dirty || busy} onClick={() => setDraft(brand.policy)}>Undo changes</button><button className="button primary" disabled={!dirty || busy || Boolean(problem)}>{busy ? 'Saving' : 'Save policy'}</button></div>}</div></form></Fold>
  </li>
}
