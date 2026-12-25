import React, { useEffect, useState } from 'react'
import { Logo } from '../ui/logo'

type HistoryItem = { id: string; actor: string; channel: string; text: string }
type Proposal = { language?: string; proposal_id: string | null; date: string | null; slot: string | null; state: string; confirmation_status: string; operation: string | null; action: string | null; offer: string | null; history: HistoryItem[] }

const copy = {
  en: ['Delivery recovery', 'Proposed delivery', 'Reply', 'Send reply', 'Confirm', 'Stop messages', 'Conversation history', 'You have opted out of messages for this delivery.', 'Your confirmation has been recorded.', 'Courier verified the new delivery slot.', 'The courier’s shipment record matches your requested slot.', 'We’re checking whether the courier applied the change.', 'The courier update could not be applied. Please contact the delivery team.', 'Your message could not be confirmed. Try again using your recovery link.', 'This delivery link is unavailable or has expired.'],
  hi: ['डिलीवरी सहायता', 'प्रस्तावित डिलीवरी', 'जवाब', 'जवाब भेजें', 'पुष्टि करें', 'संदेश बंद करें', 'बातचीत का इतिहास', 'इस डिलीवरी के लिए संदेश बंद कर दिए गए हैं।', 'आपकी पुष्टि दर्ज हो गई है।', 'कूरियर ने नया समय पक्का किया।', 'कूरियर का रिकॉर्ड आपके चुने हुए समय से मेल खाता है।', 'हम जाँच रहे हैं कि कूरियर ने बदलाव किया है या नहीं।', 'कूरियर अपडेट नहीं हो सका। डिलीवरी टीम से संपर्क करें।', 'संदेश की पुष्टि नहीं हुई। अपने लिंक से फिर कोशिश करें।', 'यह लिंक उपलब्ध नहीं है या इसकी अवधि समाप्त हो गई है।'],
  hinglish: ['Delivery help', 'Delivery ka naya time', 'Jawaab', 'Jawaab bhejein', 'Confirm karein', 'Messages band karein', 'Pichhli baatcheet', 'Is delivery ke messages band ho gaye hain.', 'Aapki confirmation darj ho gayi hai.', 'Courier ne naya slot confirm kiya.', 'Courier ka record aapke slot se match karta hai.', 'Hum courier ka update check kar rahe hain.', 'Courier update nahi hua. Delivery team se baat karein.', 'Jawaab confirm nahi hua. Apne link se phir try karein.', 'Yeh link unavailable hai ya expire ho gaya hai.'],
  ta: ['டெலிவரி உதவி', 'முன்மொழியப்பட்ட டெலிவரி', 'பதில்', 'பதிலை அனுப்பவும்', 'உறுதிசெய்யவும்', 'செய்திகளை நிறுத்தவும்', 'உரையாடல் வரலாறு', 'இந்த டெலிவரிக்கான செய்திகள் நிறுத்தப்பட்டன.', 'உங்கள் உறுதிப்படுத்தல் பதிவானது.', 'புதிய நேரத்தை கூரியர் உறுதிசெய்தார்.', 'கூரியர் பதிவு நீங்கள் கேட்ட நேரத்துடன் பொருந்துகிறது.', 'கூரியர் மாற்றத்தைச் செய்தாரா என்று சரிபார்க்கிறோம்.', 'கூரியர் மாற்றம் செய்ய முடியவில்லை. டெலிவரி குழுவைத் தொடர்புகொள்ளுங்கள்.', 'பதில் உறுதியாகவில்லை. உங்கள் இணைப்பில் மீண்டும் முயலுங்கள்.', 'இந்த இணைப்பு கிடைக்கவில்லை அல்லது காலாவதியானது.'],
}

export default function RecoveryChat() {
  const [credentials] = useState(() => ({
    conversation: new URLSearchParams(location.search).get('conversation'),
    token: new URLSearchParams(location.hash.slice(1)).get('token'),
  }))
  const [proposal, setProposal] = useState<Proposal>()
  const [message, setMessage] = useState('')
  const [feedback, setFeedback] = useState('Loading your delivery proposal…')
  const [pending, setPending] = useState(false)
  const [closed, setClosed] = useState(false)
  const [language, setLanguage] = useState<keyof typeof copy>('en')
  const t = copy[language]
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
        if (initial && data.language && data.language in copy) setLanguage(data.language as keyof typeof copy)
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
        setFeedback(data.reply || 'Your confirmation has been recorded. The delivery team still needs to update the courier.')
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

  return <main className="gate wide"><section className="card gate-card">
    <div className="row between"><Logo size={30} /></div>
    <label className="field">Language / भाषा / மொழி<select value={language} onChange={e => setLanguage(e.target.value as keyof typeof copy)}>
      <option value="en">English</option><option value="hi">हिन्दी</option><option value="hinglish">Hinglish</option><option value="ta">தமிழ்</option>
    </select></label>
    <h1>{t[0]}</h1>
    {proposal?.date && !closed && <p>{t[1]}: <strong>{proposal.date}, {proposal.slot}</strong> (IST)</p>}
    {proposal?.offer && proposal.action !== 'reattempt' && !closed && feedback !== proposal.offer && <p>{proposal.offer}</p>}
    {!closed && proposal?.operation === 'verified' && proposal.action === 'reattempt' && <p><strong>{t[9]}</strong></p>}
    {!closed && proposal?.operation === 'observed_match' && proposal.action === 'reattempt' && <p><strong>{t[10]}</strong></p>}
    {!closed && proposal?.operation === 'uncertain' && <p>{t[11]}</p>}
    {!closed && proposal?.operation === 'rejected' && <p>{t[12]}</p>}
    <p role="status">{closed ? t[7] : feedback.startsWith(copy.en[8]) ? t[8]
      : feedback === copy.en[13] ? t[13] : feedback === copy.en[14] ? t[14] : feedback}</p>
    {!!proposal?.history.length && <ol className="chat" aria-label={t[6]}>
      {proposal.history.map(item => <li className="bubble" key={item.id} data-actor={item.actor}>{item.text}
        <small>{item.channel === 'simulator' ? 'Simulated outreach' : item.actor === 'operator' ? 'Delivery team' : item.actor === 'agent' ? 'Artioq' : 'You'}</small>
      </li>)}
    </ol>}
    {proposal && !closed && <form onSubmit={event => { event.preventDefault(); send(message) }}>
      <label className="field">{t[2]}<input value={message} onChange={event => setMessage(event.target.value)}
        required maxLength={2000} /></label>
      <div className="row"><button className="button primary" disabled={pending} type="submit">{t[3]}</button>
      {proposal.proposal_id && proposal.confirmation_status === 'pending' && proposal.state !== 'HUMAN_OWNED' &&
        <button className="button" disabled={pending} type="button" onClick={() => send(({en:'yes',hi:'हाँ',hinglish:'haan',ta:'ஆம்'})[language])}>{t[4]}</button>}
      <button className="button quiet" disabled={pending} type="button" onClick={() => send('STOP')}>{t[5]}</button></div>
    </form>}
  </section></main>
}
