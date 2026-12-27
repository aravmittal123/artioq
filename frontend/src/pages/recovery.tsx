import { Send } from 'lucide-react'
import React, { useEffect, useRef, useState } from 'react'
import { Case, Message } from '../lib/types'
import { CourierBadge, Thread } from '../ui/case'
import { Notice, StatusBadge } from '../ui/kit'
import { Logo } from '../ui/logo'

type Proposal = { language?: string; proposal_id: string | null; date: string | null; slot: string | null; state: string; confirmation_status: string; operation: string | null; action: string | null; offer: string | null; history: Message[]; owner: string; test: boolean; courier: Case['courier'] }

const copy = {
  en: ['Delivery recovery', 'Proposed delivery', 'Reply', 'Send reply', 'Confirm', 'Stop messages', 'Conversation history', 'You have opted out of messages for this delivery.', 'Your confirmation has been recorded.', 'Courier verified the new delivery slot.', 'The courier’s shipment record matches your requested slot.', 'We’re checking whether the courier applied the change.', 'The courier update could not be applied. Please contact the delivery team.', 'Your message could not be confirmed. Try again using your recovery link.', 'This delivery link is unavailable or has expired.'],
  hi: ['डिलीवरी सहायता', 'प्रस्तावित डिलीवरी', 'जवाब', 'जवाब भेजें', 'पुष्टि करें', 'संदेश बंद करें', 'बातचीत का इतिहास', 'इस डिलीवरी के लिए संदेश बंद कर दिए गए हैं।', 'आपकी पुष्टि दर्ज हो गई है।', 'कूरियर ने नया समय पक्का किया।', 'कूरियर का रिकॉर्ड आपके चुने हुए समय से मेल खाता है।', 'हम जाँच रहे हैं कि कूरियर ने बदलाव किया है या नहीं।', 'कूरियर अपडेट नहीं हो सका। डिलीवरी टीम से संपर्क करें।', 'संदेश की पुष्टि नहीं हुई। अपने लिंक से फिर कोशिश करें।', 'यह लिंक उपलब्ध नहीं है या इसकी अवधि समाप्त हो गई है।'],
  hinglish: ['Delivery help', 'Delivery ka naya time', 'Jawaab', 'Jawaab bhejein', 'Confirm karein', 'Messages band karein', 'Pichhli baatcheet', 'Is delivery ke messages band ho gaye hain.', 'Aapki confirmation darj ho gayi hai.', 'Courier ne naya slot confirm kiya.', 'Courier ka record aapke slot se match karta hai.', 'Hum courier ka update check kar rahe hain.', 'Courier update nahi hua. Delivery team se baat karein.', 'Jawaab confirm nahi hua. Apne link se phir try karein.', 'Yeh link unavailable hai ya expire ho gaya hai.'],
  ta: ['டெலிவரி உதவி', 'முன்மொழியப்பட்ட டெலிவரி', 'பதில்', 'பதிலை அனுப்பவும்', 'உறுதிசெய்யவும்', 'செய்திகளை நிறுத்தவும்', 'உரையாடல் வரலாறு', 'இந்த டெலிவரிக்கான செய்திகள் நிறுத்தப்பட்டன.', 'உங்கள் உறுதிப்படுத்தல் பதிவானது.', 'புதிய நேரத்தை கூரியர் உறுதிசெய்தார்.', 'கூரியர் பதிவு நீங்கள் கேட்ட நேரத்துடன் பொருந்துகிறது.', 'கூரியர் மாற்றத்தைச் செய்தாரா என்று சரிபார்க்கிறோம்.', 'கூரியர் மாற்றம் செய்ய முடியவில்லை. டெலிவரி குழுவைத் தொடர்புகொள்ளுங்கள்.', 'பதில் உறுதியாகவில்லை. உங்கள் இணைப்பில் மீண்டும் முயலுங்கள்.', 'இந்த இணைப்பு கிடைக்கவில்லை அல்லது காலாவதியானது.'],
}

const yes = { en: 'yes', hi: 'हाँ', hinglish: 'haan', ta: 'ஆம்' }

/** The customer's own chat, opened with a private link. */
export default function RecoveryChat() {
  const [credentials] = useState(() => ({
    conversation: new URLSearchParams(location.search).get('conversation'),
    token: new URLSearchParams(location.hash.slice(1)).get('token'),
  }))
  const [proposal, setProposal] = useState<Proposal>()
  const [message, setMessage] = useState('')
  const [feedback, setFeedback] = useState('Loading your delivery proposal…')
  const [pending, setPending] = useState<string | null>(null)
  const attempt = useRef({ words: '', id: '' })
  const body = useRef<HTMLDivElement>(null)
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
          ? 'You have opted out of messages for this delivery.' : '')
      })
      .catch(() => { if (active && initial) setFeedback('This delivery link is unavailable or has expired.') })
    }
    refresh(true)
    const timer = window.setInterval(() => refresh(false), 8000)
    return () => { active = false; window.clearInterval(timer) }
  }, [credentials, endpoint, authorization])
  const count = proposal?.history.length
  useEffect(() => { body.current?.scrollTo({ top: body.current.scrollHeight, behavior: 'smooth' }) }, [count, pending])

  async function send(text: string) {
    const words = text.trim()
    if (!proposal || pending || !words) return
    setPending(words); setMessage(''); setFeedback('')
    // A message sent again after a lost answer keeps its ID, so the server answers it once.
    if (attempt.current.words !== words) attempt.current = { words, id: crypto.randomUUID() }
    try {
      const response = await fetch(endpoint + '/messages', {
        method: 'POST', headers: { Authorization: authorization, 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: words, proposal_id: proposal.proposal_id, message_id: attempt.current.id }),
      })
      if (!response.ok) throw new Error()
      const data = await response.json()
      attempt.current = { words: '', id: '' }
      if (data.decision === 'STOP_CONTACT') setClosed(true)
      const refreshed = await fetch(endpoint, { headers: { Authorization: authorization }, cache: 'no-store' })
      if (!refreshed.ok) { setFeedback(data.reply ?? ''); return }
      const next: Proposal = await refreshed.json()
      setProposal(next)
      // An address or payment link is not kept in the history, so the full reply is shown once here.
      if (data.reply && next.offer !== data.reply && next.history[next.history.length - 1]?.text !== data.reply && next.owner !== 'HUMAN') setFeedback(data.reply)
    } catch {
      setMessage(words)
      setFeedback(copy.en[13])
    } finally {
      setPending(null)
    }
  }

  const waiting = proposal?.proposal_id && proposal.confirmation_status === 'pending' && proposal.state !== 'HUMAN_OWNED'
  const result = proposal?.operation === 'uncertain' ? t[11] : proposal?.operation === 'rejected' ? t[12]
    : proposal?.confirmation_status === 'confirmed' && !proposal.operation ? t[8]
    : proposal?.action !== 'reattempt' ? null : proposal.operation === 'verified' ? t[9] : proposal.operation === 'observed_match' ? t[10] : null
  const translated = feedback === copy.en[13] ? t[13] : feedback === copy.en[14] ? t[14] : feedback
  return <div className="try recovery"><header className="topbar"><Logo size={28} /><div className="row push">{proposal?.test && <StatusBadge value="web_test" tone="info">Test parcel</StatusBadge>}<CourierBadge courier={proposal?.courier ?? null} /></div></header>
    <main className="content"><section className="card lab-chat" aria-label={t[0]}>
      <div className="conversation-head"><div className="row"><span className="avatar" aria-hidden>A</span><div><h1>{t[0]}</h1><p className="small muted">{pending ? '…' : 'Artioq'}</p></div></div>
        <label className="field compact"><span className="sr-only">Language / भाषा / மொழி</span><select value={language} onChange={event => setLanguage(event.target.value as keyof typeof copy)}>
          <option value="en">English</option><option value="hi">हिन्दी</option><option value="hinglish">Hinglish</option><option value="ta">தமிழ்</option></select></label></div>
      <div className="conversation-body wallpaper" ref={body} tabIndex={0} role="log" aria-label={t[6]}><Thread messages={proposal?.history ?? []} pending={pending} phone mine /></div>
      <div className="conversation-foot">
        {closed ? <Notice tone="warn">{t[7]}</Notice> : <>
          {result && <Notice tone={proposal?.operation === 'uncertain' || proposal?.operation === 'rejected' ? 'warn' : 'good'}>{result}</Notice>}
          {translated && <p role="status">{translated}</p>}
          {waiting && <div className="offer">{proposal.history[proposal.history.length - 1]?.text !== proposal.offer && <p>{proposal.offer}</p>}<button className="button compact" disabled={Boolean(pending)} type="button" onClick={() => send(yes[language])}>{t[4]}</button></div>}
          {proposal && <form className="composer field" onSubmit={event => { event.preventDefault(); send(message) }}>
            <textarea rows={1} aria-label={t[2]} placeholder={t[2]} value={message} onChange={event => setMessage(event.target.value)} maxLength={2000}
              onKeyDown={event => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); send(message) } }} />
            <button className="button primary" disabled={Boolean(pending) || !message.trim()} type="submit"><Send size={15} aria-hidden />{t[3]}</button></form>}
          {proposal && <button className="button quiet compact" disabled={Boolean(pending)} type="button" onClick={() => send('STOP')}>{t[5]}</button>}</>}
      </div></section></main></div>
}
