import { BookOpen, Code2, ExternalLink, Network, Pause, Play } from 'lucide-react'
import React from 'react'
import { ARCHITECTURE, JUDGE_GUIDE, REPOSITORY } from '../lib/links'
import { usePreference } from '../lib/prefs'
import { Link } from '../lib/router'
import '../styles/guide.css'
import { Card, PageHeader, StatusBadge } from '../ui/kit'
import { Scene, SceneName } from '../ui/scenes'
import { useWorkspace } from './shell'

type Step = { to: string; name: string; text: string; scene: SceneName }
const parcel: Step = { to: '/app/queue', name: 'Open that parcel in the queue', text: 'The timeline shows each saved step. A courier change is marked verified only after a read of the courier’s record.', scene: 'parcel' }
const shared: Step[] = [
  { to: '/app/conversations', name: 'Take over a conversation', text: 'Automation pauses while you are in control. Return it when you are done.', scene: 'takeover' },
  { to: '/app', name: 'Read the command center', text: 'Each metric has a definition. Charts can be shown as tables.', scene: 'metrics' },
  { to: '/app/evaluation', name: 'Check the evidence', text: 'Saved test results, split into real courier, simulated and local.', scene: 'evidence' },
]
const guestSteps: Step[] = [
  { to: '/app/demo', name: 'Play a customer', text: 'Pick “Customer unreachable” and a language. Reply in your own words, then say yes to the offer.', scene: 'customer' }, parcel,
  { to: '/app/demo', name: 'Try the lost courier response', text: 'The courier saves the change but its answer is lost. Artioq settles it by reading. The courier receives one change, not two.', scene: 'lost' }, ...shared]
const ownerSteps: Step[] = [
  { to: '/app/queue', name: 'Open the queue', text: 'Every failed delivery, with its state and next step.', scene: 'queue' }, parcel,
  { to: '/app/integrations', name: 'Check integration health', text: 'What was last observed for each connection.', scene: 'health' }, ...shared]
const documents = [[JUDGE_GUIDE, 'Judge guide with API examples', BookOpen], [ARCHITECTURE, 'Technical architecture', Network], [REPOSITORY, 'Source code', Code2]] as const

export default function Guide() {
  const { guest } = useWorkspace()
  const [motion, setMotion] = usePreference('guide-motion', 'on')
  const paused = motion === 'off'
  return <><PageHeader title="How to evaluate Artioq" description="About three minutes from start to finish. Skip any step." />
    <section className="stack" aria-labelledby="tour-title">
      <div className="tour-head"><div><h2 id="tour-title">A short tour</h2><p className="muted">Choose a step to open its page. The drawings show the idea, not live data.</p></div>
        <button className="button compact motion-toggle" onClick={() => setMotion(paused ? 'on' : 'off')}>{paused ? <Play size={14} aria-hidden /> : <Pause size={14} aria-hidden />}{paused ? 'Play motion' : 'Pause motion'}</button></div>
      <ol className="tour-steps" data-paused={paused}>{(guest ? guestSteps : ownerSteps).map((step, index) => <li key={step.scene} className="card">
        <Scene name={step.scene} /><div className="tour-text"><b aria-hidden>{index + 1}</b><div><h3><Link to={step.to}>{step.name}</Link></h3><p>{step.text}</p></div></div></li>)}</ol>
    </section>
    <Card title="Three ways to evaluate"><dl className="ways">
      <div><dt>Instant web chat<StatusBadge value="simulated">Simulated courier</StatusBadge></dt><dd>This demo and the public AI agent chat. Real engine, synthetic data, simulated courier. No account or key.</dd></div>
      <div><dt>Telegram<StatusBadge value="optional" tone="info">Optional, approved testers</StatusBadge></dt><dd>A genuine Telegram chat about a disposable Dellivery sandbox parcel. The owner approves each tester. Judging does not depend on it.</dd></div>
      <div><dt>Evaluator API<StatusBadge value="sandbox" tone="good">Real sandbox</StatusBadge></dt><dd>The two competition endpoints. They use the Dellivery sandbox key you send and change real sandbox shipments. No sign-in.</dd></div></dl>
      <p className="small muted" style={{ marginTop: 14 }}>Voice calls are built and turned off. Guests can only simulate one.</p></Card>
    <Card title="Documents"><ul className="documents">{documents.map(([href, name, Icon]) => <li key={href}><a href={href} target="_blank" rel="noreferrer"><Icon size={18} aria-hidden /><span>{name}</span><ExternalLink size={14} aria-hidden /></a></li>)}</ul></Card></>
}
