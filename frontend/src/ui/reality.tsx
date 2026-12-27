import { MessageCircle } from 'lucide-react'
import React from 'react'
import { Link } from '../lib/router'
import { Card, StatusBadge, Tone } from './kit'

const kinds: [string, Tone, string, string[]][] = [
  ['Live integration', 'good', 'A genuine outside service answered. Dellivery’s sandbox is a test system, not live deliveries.', ['Dellivery sandbox', 'Evaluator API', 'NVIDIA clarification', 'Telegram, approved testers only']],
  ['Simulated', 'brand', 'The recovery engine is real. The other side is made up inside Artioq.', ['Courier in the web chat and guest demo', 'First messages and reminders', 'Voice call simulator']],
  ['Local tests', 'info', 'Run on a computer with stand-ins. No outside service was contacted.', ['Automated tests', 'Pilot conversations']],
  ['Not verified', 'warn', 'Nobody has shown that these work.', ['A genuine phone call', 'Telegram in Hindi, Hinglish or Tamil', 'Accuracy on hidden tests', 'Native review of Hindi and Tamil']],
]

/** Tells a judge what kind of proof stands behind each part. */
export function Reality() {
  return <Card title="What is real and what is not" actions={<Link className="button primary" to="/try"><MessageCircle size={16} aria-hidden />Try AI Agent</Link>}
    description="The customer chat opens at once. It needs no account, key or Telegram."><dl className="reality">{kinds.map(([name, tone, text, items]) => <div key={name}>
      <dt><StatusBadge value="" tone={tone}>{name}</StatusBadge></dt><dd>{text}</dd><dd><ul>{items.map(item => <li key={item}>{item}</li>)}</ul></dd></div>)}</dl></Card>
}
