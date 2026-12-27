import { ArrowRight, Check, CircleAlert, MapPin, Menu, MessageCircle, Pause, Play, RotateCcw, ShieldCheck, X } from 'lucide-react'
import React, { useEffect, useRef, useState } from 'react'
import '../styles/landing.css'
import { session, useQuery } from '../lib/api'
import { ARCHITECTURE, JUDGE_GUIDE, REPOSITORY } from '../lib/links'
import { useTheme } from '../lib/prefs'
import { Link } from '../lib/router'
import { SystemStatus } from '../lib/types'
import { Drawer, Segments, StatusBadge } from '../ui/kit'
import { Logo } from '../ui/logo'

const sections = [['#product', 'Product'], ['#how', 'How it works'], ['#capabilities', 'What works today'], ['#evaluate', 'Live demo']] as const

export default function Landing() {
  const [menu, setMenu] = useState(false)
  const [theme, toggle] = useTheme()
  const enter = session.token ? '/app' : '/start'
  useEffect(() => { document.title = 'Artioq · Intelligent Delivery Recovery' }, [])
  const outside = <><a href={ARCHITECTURE} target="_blank" rel="noreferrer">Technical architecture</a><a href={REPOSITORY} target="_blank" rel="noreferrer">GitHub</a></>
  return <div className="landing"><a className="skip" href="#main">Skip to content</a>
    <header className="land-nav"><div className="land-wrap"><Link to="/" aria-label="Artioq home"><Logo size={30} /></Link>
      <nav aria-label="Main">{sections.map(([href, name]) => <a key={href} href={href}>{name}</a>)}{outside}</nav>
      <div className="row"><Link className="button quiet land-signin" to="/signin">Sign in</Link><Link className="button primary" to="/try">Try AI Agent</Link><button className="button icon land-menu" aria-label="Open menu" onClick={() => setMenu(true)}><Menu size={18} /></button></div></div></header>
    <Drawer open={menu} onClose={() => setMenu(false)} name="Menu" side="left"><div className="land-drawer"><div className="row between"><Logo /><button className="button icon quiet" aria-label="Close menu" onClick={() => setMenu(false)}><X size={18} /></button></div>
      {sections.map(([href, name]) => <a key={href} href={href} onClick={() => setMenu(false)}>{name}</a>)}{outside}<Link to={enter}>Explore the operations console</Link><Link to="/signin">Sign in</Link></div></Drawer>
    <main id="main">
      <section className="hero"><div className="land-wrap"><div className="hero-text"><h1>Turn failed deliveries into successful second chances.</h1>
        <p>Artioq uses multilingual AI conversations to recover failed deliveries, resolve customer problems and safely synchronize outcomes with the transport management system.</p>
        <div className="row"><Link className="button primary large" to="/try"><MessageCircle size={18} aria-hidden />Try AI Agent</Link><Link className="button large" to={enter}>Explore live demo</Link></div>
        <p className="small muted">No account, password or API key needed. Operations staff can <Link to="/signin">sign in</Link>.</p></div><Replay /></div></section>
      <Problem /><HowItWorks /><Capabilities />
      <section className="land-section evaluate" id="evaluate"><div className="land-wrap"><h2>Three ways to evaluate Artioq</h2><p className="lead">The web chat needs nothing from you. The other two use the Dellivery sandbox, where courier updates are genuine and every parcel is a test one.</p>
        <ol className="methods">
          <li><StatusBadge value="simulated">Simulated courier</StatusBadge><h3>Instant web chat</h3><p>Play the customer in four languages. The recovery engine is real, and the parcel and courier are made up. Your private workspace is deleted after three hours.</p><Link className="button primary" to="/try">Try AI Agent<ArrowRight size={16} aria-hidden /></Link></li>
          <li><StatusBadge value="optional" tone="info">Optional, approved testers</StatusBadge><h3>Telegram</h3><p>A genuine Telegram chat about a disposable sandbox parcel. Only accounts approved by the owner can open one, so judging does not depend on it.</p><a className="button" href={JUDGE_GUIDE + '#telegram-test'} target="_blank" rel="noreferrer">How it works</a></li>
          <li><StatusBadge value="sandbox" tone="good">Real sandbox</StatusBadge><h3>Evaluator API</h3><p>Two endpoints for automated testing. Send your own Dellivery sandbox key, and confirmed changes are written to your sandbox shipment.</p><a className="button" href={JUDGE_GUIDE + '#evaluator-api'} target="_blank" rel="noreferrer">See the requests</a></li>
        </ol>
        <p className="muted">Want the operator’s side too? <Link to={enter}>Explore the operations console</Link> or <a href={JUDGE_GUIDE} target="_blank" rel="noreferrer">read the judge guide</a>.</p></div></section>
    </main><Footer theme={theme} toggle={toggle} /></div>
}

// Hero replay. The words are the engine's own, recorded from the demo lab. Only the date is filled in.
const words = {
  en: { say: 'Please deliver tomorrow evening.', yes: 'Yes', ask: 'We couldn’t reach you during delivery. What day and time would work for another attempt?', offer: 'Could you confirm delivery on {date} in the evening?', done: 'The courier confirmed the new delivery slot.' },
  hi: { say: 'कल शाम को भेज दीजिए।', yes: 'हाँ', ask: 'डिलीवरी के समय आपसे संपर्क नहीं हो सका। दोबारा किस दिन और समय पर आएँ?', offer: 'क्या {date} को शाम डिलीवरी ठीक रहेगी? पुष्टि के लिए हाँ लिखें।', done: 'कूरियर ने नई डिलीवरी का समय पक्का कर दिया है।' },
  ta: { say: 'நாளை மாலை அனுப்புங்கள்.', yes: 'ஆம்', ask: 'டெலிவரி செய்ய வந்தபோது உங்களைத் தொடர்புகொள்ள முடியவில்லை. மீண்டும் எந்த நாளில், எந்த நேரத்தில் வரலாம்?', offer: '{date} அன்று மாலை டெலிவரி செய்யலாமா? உறுதிப்படுத்த ஆம் என்று பதிலளியுங்கள்.', done: 'புதிய டெலிவரி நேரத்தைக் கூரியர் உறுதி செய்துள்ளார்.' },
}
type Language = keyof typeof words
const moments = [
  ['Delivery failed', 'The courier reports that nobody answered.'], ['Artioq asks', 'A first message goes out in the customer’s language.'], ['Customer replies', 'The reply is read as a new delivery slot.'],
  ['Offer checked', 'The slot passes the brand and courier rules, and is read back.'], ['Customer says yes', 'Only now may the courier be changed.'], ['Courier verified', 'The change is sent once, then confirmed by a separate read.'],
] as const
const nextDay = () => { const day = new Date(Date.now() + 86_400_000); const name = new Intl.DateTimeFormat('en', { weekday: 'short', timeZone: 'Asia/Kolkata' }).format(day); return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(name === 'Sun' ? new Date(+day + 86_400_000) : day) }

function Replay() {
  const still = useRef(matchMedia('(prefers-reduced-motion: reduce)').matches).current
  const last = moments.length - 1
  const [language, setLanguage] = useState<Language>('en')
  const [step, setStep] = useState(still ? last : 0)
  const [playing, setPlaying] = useState(!still)
  const panel = useRef<HTMLDivElement>(null)
  const [visible, setVisible] = useState(true)
  useEffect(() => { const watch = new IntersectionObserver(([entry]) => setVisible(entry.isIntersecting)); watch.observe(panel.current!); return () => watch.disconnect() }, [])
  useEffect(() => {
    if (!playing || !visible) return
    if (step === last) { setPlaying(false); return }
    const timer = setTimeout(() => setStep(step + 1), step === 0 ? 900 : 2300)
    return () => clearTimeout(timer)
  }, [playing, visible, step])
  const text = words[language]
  const [date] = useState(nextDay)
  const chat: [number, 'agent' | 'customer', string][] = [[1, 'agent', text.ask], [2, 'customer', text.say], [3, 'agent', text.offer.replace('{date}', date)], [4, 'customer', text.yes], [5, 'agent', text.done]]
  const go = (next: number) => { setPlaying(false); setStep(next) }
  const restart = () => { setStep(0); setPlaying(true) }
  return <div className="replay" ref={panel} aria-label="Example recovery" role="group">
    <div className="replay-head"><Segments name="Conversation language" value={language} options={[['en', 'English'], ['hi', 'हिन्दी'], ['ta', 'தமிழ்']] as const} onChange={value => { setLanguage(value); if (!still) restart() }} />
      <button className="button compact" onClick={() => step === last ? restart() : setPlaying(!playing)}>{step === last ? <><RotateCcw size={14} aria-hidden />Replay</> : playing ? <><Pause size={14} aria-hidden />Pause</> : <><Play size={14} aria-hidden />Play</>}</button></div>
    <div className="replay-parcel"><div><strong className="num">Order NH-20418</strong><span><MapPin size={13} aria-hidden />Chennai, cash on delivery</span></div>
      <span key={step === last ? 'good' : step === 0 ? 'bad' : 'warn'} className="replay-state"><StatusBadge value="" tone={step === last ? 'good' : step === 0 ? 'bad' : 'warn'}>{step === last ? 'New slot verified' : step === 0 ? 'Delivery failed' : 'Recovering'}</StatusBadge></span></div>
    <div className="replay-body"><ol className="replay-rail">{moments.map(([name], index) => <li key={name} data-state={index < step || step === last ? 'done' : index === step ? 'now' : 'next'}><button aria-current={index === step ? 'step' : undefined} onClick={() => go(index)}><i aria-hidden>{index < step || step === last ? <Check size={12} strokeWidth={3} /> : null}</i>{name}</button></li>)}</ol>
      <div className="replay-chat"><ol className="chat" lang={language}>{chat.map(([at, actor, line]) => <li className="bubble" key={at + language} data-actor={actor} data-shown={at <= step} aria-hidden={at > step}>{line}</li>)}</ol></div></div>
    <p className="replay-note" aria-live="off"><ShieldCheck size={16} aria-hidden /><span>{moments[step][1]}</span></p>
    <p className="replay-foot">Example with a made-up parcel. The replies are the demo engine’s own words.</p></div>
}

function Problem() {
  return <section className="land-section" id="product"><div className="land-wrap"><h2>A failed delivery is usually a conversation nobody had.</h2><p className="lead">The customer was out, the address was incomplete, or the cash was not ready. Most of these can be fixed with one short exchange, before the parcel is sent back.</p>
    <dl className="figures"><div><dt>of cash-on-delivery orders fail on the first attempt</dt><dd>≈18%</dd></div><div><dt>lost each time a parcel is returned to its sender</dt><dd>₹150–200</dd></div><div><dt>in which customers reply: English, Hindi, Hinglish and Tamil</dt><dd>4 languages</dd></div></dl>
    <p className="source"><CircleAlert size={15} aria-hidden />These figures come from the Dellivery competition brief. They describe the problem. They are not results achieved by Artioq.</p>
    <div className="contrast"><div><h3>Calling by hand</h3><ul><li>One person, one customer, one language at a time</li><li>Notes typed later, if at all</li><li>No proof that the courier saved the change</li></ul></div><div><h3>With Artioq</h3><ul><li>Every failed delivery gets a first message in the customer’s language</li><li>Each step is saved as it happens</li><li>A change counts only after a read of the courier’s own record</li></ul></div></div></div></section>
}

const stages: [string, string, string, string][] = [
  ['The courier reports failed deliveries', 'Artioq reads them from the Dellivery TMS in pages of 50, within the limit of 30 requests a minute. A checkpoint is saved with every page.', 'If a read fails halfway, the next visit continues from the same page.', 'tms_sync.py'],
  ['Each failure is stored once', 'Records are matched on the courier’s own event ID, so the same failure read twice creates one case.', 'Records that break the expected format are counted and set aside.', 'tms_sync.py'],
  ['A recovery conversation opens', 'The first message fits the failure reason and the customer’s listed language. If nobody answers, one reminder follows.', 'On this site, first messages and reminders are simulated. No message reaches a phone.', 'outreach_policy.py'],
  ['The customer explains the problem', 'A new day, a corrected address, online payment, a return, a person, or STOP. Requests can be combined or changed midway.', 'If a reply is unclear, Artioq asks one question instead of guessing.', 'recovery_intent.py'],
  ['The request is checked', 'Is it allowed by the brand? Is the day within the courier’s window? Can the PIN code be served?', 'The checks run when the offer is made and again just before the change.', 'recovery_policy.py'],
  ['The customer confirms', 'Artioq reads the exact change back and waits for a clear yes. A correction cancels the earlier offer.', 'A “yes” to an outdated offer changes nothing.', 'write_authorization.py'],
  ['The courier is updated and read back', 'The change is saved first, sent once with an idempotency key, then compared with the courier’s record.', 'If the courier’s answer is lost, Artioq reads. It never sends the change again blindly.', 'tms_reconciliation.py'],
  ['The console shows what happened', 'Every step appears on the shipment’s timeline, from the first failure to the verified result.', 'Anything unsettled is marked for a person.', 'insights.py'],
]
function HowItWorks() {
  const [open, setOpen] = useState(0)
  const [, text, guard, file] = stages[open]
  return <section className="land-section tinted" id="how"><div className="land-wrap"><h2>How one parcel is recovered</h2><p className="lead">Choose a step to see what happens and what protects the customer.</p>
    <div className="how"><ol>{stages.map(([name], index) => <li key={name}><button aria-expanded={index === open} aria-controls="how-detail" onClick={() => setOpen(index)}><b className="num">{index + 1}</b>{name}</button>{index === open && <div className="how-inline"><Detail text={text} guard={guard} file={file} /></div>}</li>)}</ol>
      <div className="how-detail" id="how-detail" aria-live="polite" key={open}><h3>{stages[open][0]}</h3><Detail text={text} guard={guard} file={file} /></div></div></div></section>
}
const Detail = ({ text, guard, file }: { text: string; guard: string; file: string }) => <><p>{text}</p><p className="guard"><ShieldCheck size={17} aria-hidden />{guard}</p><a className="small" href={`${REPOSITORY}/blob/main/backend/app/${file}`} target="_blank" rel="noreferrer">See {file}</a></>

const abilities: [string, string, 'good' | 'brand' | 'neutral', string][] = [
  ['Verified courier updates', 'New slot, corrected address, online payment, return to sender and opt-out, each confirmed by a separate read.', 'good', 'Checked on the real sandbox'],
  ['Recovery from lost responses', 'A courier answer that never arrives is settled by reading, without a repeated change.', 'brand', 'Tested with simulated faults'],
  ['Four languages', 'English, Hindi, Hinglish and Tamil, including mixed requests and corrections. Native speakers have not reviewed the replies yet.', 'good', 'Checked on the real sandbox'],
  ['Human takeover', 'An operator can take any conversation. Automation stops at once and resumes only when returned.', 'brand', 'Try it in the demo'],
  ['Brand policies', 'Each brand sets its allowed changes, languages and tone.', 'brand', 'Try it in the demo'],
  ['Outreach and reminders', 'First message, one reminder, and a stop when the customer replies or opts out.', 'neutral', 'Simulated only'],
  ['Voice calls', 'Built for Sarvam with consent, credit limits and human review. No genuine call has been made yet.', 'neutral', 'Built, turned off'],
]
function Capabilities() {
  return <section className="land-section" id="capabilities"><div className="land-wrap"><h2>What works today</h2><p className="lead">Each item says how it was checked. The <Link to={session.token ? '/app/evaluation' : '/start'}>evaluation lab</Link> in the demo shows the results.</p>
    <dl className="abilities">{abilities.map(([name, text, tone, state]) => <div key={name}><dt>{name}</dt><dd>{text}</dd><dd><StatusBadge value="" tone={tone}>{state}</StatusBadge></dd></div>)}</dl></div></section>
}

const courier: Record<string, string> = { healthy: 'connected and up to date', synchronizing: 'connected, first full scan in progress', degraded: 'connected, last sync visit did not finish', stale: 'no recent sync', not_observed: 'no sync recorded yet', disabled: 'not connected' }
function Footer({ theme, toggle }: { theme: string; toggle: () => void }) {
  const { data } = useQuery<SystemStatus>('/api/v1/system/status', { fresh: 60_000 })
  return <footer className="land-foot"><div className="land-wrap"><div className="stack-small"><Logo size={26} /><p>Intelligent delivery recovery. Built for the Dellivery NDR Rescue challenge.</p></div>
    <nav aria-label="Footer"><a href={REPOSITORY} target="_blank" rel="noreferrer">GitHub repository</a><a href={ARCHITECTURE} target="_blank" rel="noreferrer">Technical architecture</a><a href={JUDGE_GUIDE} target="_blank" rel="noreferrer">Judge guide</a><Link to="/signin">Operations sign in</Link></nav>
    <div className="stack-small small"><p><strong>Demo data.</strong> Every parcel, name and message in the guest demo is made up. Its courier runs inside Artioq.</p><p><strong>Dellivery sandbox.</strong> {data ? `Status: ${courier[data.courier.state]}.` : 'Status is loading.'} The sandbox is a test system, not live deliveries.</p>
      <button className="button compact" style={{ justifySelf: 'start' }} onClick={toggle}>Use {theme === 'dark' ? 'light' : 'dark'} theme</button></div></div></footer>
}
