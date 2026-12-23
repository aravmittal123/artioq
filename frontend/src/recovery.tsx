import React, { useEffect, useState } from 'react'

type HistoryItem = { id: string; actor: string; channel: string; text: string }
type Proposal = { proposal_id: string | null; date: string | null; slot: string | null; state: string; confirmation_status: string; operation: string | null; history: HistoryItem[] }

export function RecoveryChat() {
  const [credentials] = useState(() => ({
    conversation: new URLSearchParams(location.search).get('conversation'),
    token: new URLSearchParams(location.hash.slice(1)).get('token'),
  }))
  const [proposal, setProposal] = useState<Proposal>()
  const [message, setMessage] = useState('')
  const [feedback, setFeedback] = useState('Loading your delivery proposal…')
  const [pending, setPending] = useState(false)
  const [closed, setClosed] = useState(false)
  const endpoint = '/api/v1/customer/recovery/' + encodeURIComponent(credentials.conversation || '')
  const authorization = 'Bearer ' + credentials.token

  useEffect(() => {
    if (!credentials.conversation || !credentials.token) {
      setFeedback('Open the recovery link shared by your delivery team.')
      return
    }
    let active = true
    function refresh(initial: boolean) {
      return fetch(endpoint, { headers: { Authorization: authorization }, cache: 'no-store' })
      .then(async response => {
        if (!response.ok) throw new Error()
        const data: Proposal = await response.json()
        if (!active) return
        setProposal(data)
        setClosed(data.state === 'OPTED_OUT')
        if (initial || data.state === 'OPTED_OUT') setFeedback(data.state === 'OPTED_OUT'
          ? 'You have opted out of messages for this delivery.'
          : data.confirmation_status === 'confirmed' ? 'Your confirmation has been recorded.' : '')
      })
      .catch(() => { if (active && initial) setFeedback('This delivery link is unavailable or has expired.') })
    }
    refresh(true)
    const timer = window.setInterval(() => refresh(false), 15000)
    return () => { active = false; window.clearInterval(timer) }
  }, [credentials, endpoint, authorization])

  async function send(text: string) {
    if (!proposal || pending || !text.trim()) return
    setPending(true)
    try {
      const response = await fetch(endpoint + '/messages', {
        method: 'POST', headers: { Authorization: authorization, 'Content-Type': 'application/json' },
        body: JSON.stringify({ text, proposal_id: proposal.proposal_id }),
      })
      if (!response.ok) throw new Error()
      const data = await response.json()
      const refreshed = await fetch(endpoint, { headers: { Authorization: authorization }, cache: 'no-store' })
      if (refreshed.ok) setProposal(await refreshed.json())
      if (data.decision === 'STOP_CONTACT') {
        setClosed(true)
        setFeedback('You have opted out of messages for this delivery.')
      } else if (data.decision === 'CONFIRMED') {
        setFeedback('Your confirmation has been recorded. The delivery team still needs to update the courier.')
      } else {
        if (!refreshed.ok && data.proposal) setProposal({ ...proposal, ...data.proposal, confirmation_status: 'pending' })
        else if (!refreshed.ok && data.reply) setProposal({ ...proposal, proposal_id: null, date: null, slot: null })
        setFeedback(data.reply || 'Reply “yes” to confirm an active proposal or “STOP” to opt out.')
      }
      setMessage('')
    } catch {
      setFeedback('Your message could not be confirmed. Try again using your recovery link.')
    } finally {
      setPending(false)
    }
  }

  return <main className="login customer-chat"><section className="login-card customer-card">
    <img src="/artioq-logo.png" alt="Artioq Smart Logistics" />
    <h1>Delivery recovery</h1>
    {proposal?.proposal_id && !closed && <p>Proposed delivery: <strong>{proposal.date}, {proposal.slot}</strong> (India time)</p>}
    {!closed && proposal?.operation === 'verified' && <p><strong>Courier verified the new delivery slot.</strong></p>}
    {!closed && proposal?.operation === 'observed_match' && <p><strong>The courier’s shipment record matches your requested slot.</strong></p>}
    {!closed && proposal?.operation === 'uncertain' && <p>We’re checking whether the courier applied the change.</p>}
    {!closed && proposal?.operation === 'rejected' && <p>The courier update could not be applied. Please contact the delivery team.</p>}
    <p role="status">{feedback}</p>
    {!!proposal?.history.length && <ol className="customer-history" aria-label="Conversation history">
      {proposal.history.map(item => <li key={item.id} data-actor={item.actor}>
        <strong>{item.channel === 'simulator' ? 'Simulated outreach' : item.actor === 'operator' ? 'Delivery team' : item.actor === 'agent' ? 'Artioq' : 'You'}</strong>
        {item.text}
      </li>)}
    </ol>}
    {proposal && !closed && <form onSubmit={event => { event.preventDefault(); send(message) }}>
      <label>Reply<input value={message} onChange={event => setMessage(event.target.value)}
        required maxLength={2000} placeholder="Reply yes or STOP" /></label>
      <button disabled={pending} type="submit">Send reply</button>
      {proposal.proposal_id && proposal.confirmation_status === 'pending' && proposal.state !== 'HUMAN_OWNED' &&
        <button disabled={pending} type="button" onClick={() => send('yes')}>Confirm this slot</button>}
      <button disabled={pending} type="button" onClick={() => send('STOP')}>Stop messages</button>
    </form>}
  </section></main>
}
