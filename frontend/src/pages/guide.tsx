import React from 'react'
import { ARCHITECTURE, JUDGE_GUIDE, REPOSITORY } from '../lib/links'
import { Link } from '../lib/router'
import { Card, PageHeader } from '../ui/kit'
import { useWorkspace } from './shell'

export default function Guide() {
  const { guest } = useWorkspace()
  return <><PageHeader title="How to evaluate Artioq" description="About three minutes from start to finish. Skip any step." />
    <div className="grid"><Card className="seven" title="A short tour"><ol className="steps">
      {[[guest ? '/app/demo' : '/app/queue', guest ? 'Play a customer' : 'Open the queue', guest ? 'Pick “Customer unreachable” and a language. Reply in your own words, then say yes to the offer.' : 'Every failed delivery, with its state and next step.'],
        ['/app/queue', 'Open that parcel in the queue', 'The timeline shows each saved step. A courier change is marked verified only after a read of the courier’s record.'],
        guest ? ['/app/demo', 'Try the lost courier response', 'The courier saves the change but its answer is lost. Artioq settles it by reading. The courier receives one change, not two.'] : ['/app/integrations', 'Check integration health', 'What was last observed for each connection.'],
        ['/app/conversations', 'Take over a conversation', 'Automation pauses while you are in control. Return it when you are done.'], ['/app', 'Read the command center', 'Each metric has a definition. Charts can be shown as tables.'], ['/app/evaluation', 'Check the evidence', 'Saved test results, split into real courier, simulated and local.']].map(([to, name, text], index) => <li key={index}><div><Link to={to}>{name}</Link><p>{text}</p></div></li>)}</ol></Card>
      <div className="five stack"><Card title="Three separate ways to test"><dl className="stack"><div><dt><strong>Guest demo</strong></dt><dd className="muted">Free and private. Real engine, synthetic data, simulated courier. No keys.</dd></div><div><dt><strong>Evaluator API</strong></dt><dd className="muted">The two competition endpoints. They use the Dellivery sandbox key you send and change real sandbox shipments. No sign-in.</dd></div><div><dt><strong>Voice calls</strong></dt><dd className="muted">Built for Sarvam and turned off. A genuine call costs credit and needs the owner’s approval. Guests can only simulate one.</dd></div></dl></Card>
        <Card title="Documents"><ul className="stack-small"><li><a href={JUDGE_GUIDE} target="_blank" rel="noreferrer">Judge guide with API examples</a></li><li><a href={ARCHITECTURE} target="_blank" rel="noreferrer">Technical architecture</a></li><li><a href={REPOSITORY} target="_blank" rel="noreferrer">Source code</a></li></ul></Card></div></div></>
}
