const india = (options: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat('en-IN', { timeZone: 'Asia/Kolkata', ...options })
const full = india({ day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit', hour12: true })
const exact = india({ day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit', second: '2-digit', hour12: true })
const short = india({ day: 'numeric', month: 'short' })
const clock = india({ hour: 'numeric', minute: '2-digit', hour12: true })
const iso = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' })

export const at = (value: string) => full.format(new Date(value))
export const precisely = (value: string) => exact.format(new Date(value)) + ' IST'
export const time = (value: string) => clock.format(new Date(value))
export const day = (value: string) => short.format(new Date(value.length === 10 ? value + 'T12:00:00+05:30' : value))
export const today = (offset = 0) => iso.format(Date.now() + offset * 86_400_000)

export function ago(value: string | number) {
  const minutes = Math.max(0, Math.round((Date.now() - new Date(value).getTime()) / 60_000))
  return minutes < 1 ? 'just now' : minutes < 60 ? `${minutes} min ago` : minutes < 1440 ? `${Math.round(minutes / 60)} h ago` : `${Math.round(minutes / 1440)} d ago`
}

export const number = (value: number) => value.toLocaleString('en-IN')
export const rupees = (value: number) => '₹' + value.toLocaleString('en-IN')
export const paise = (value: number | null | undefined) => value === null || value === undefined ? 'Not recorded' : '₹' + (value / 100).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
export const duration = (minutes: number) => minutes < 1 ? '<1 min' : minutes < 90 ? `${Math.round(minutes)} min` : `${(minutes / 60).toFixed(1)} h`
export const percent = (part: number, whole: number) => whole ? `${Math.round(1000 * part / whole) / 10}%` : 'No data'

const names: Record<string, string> = {
  CUSTOMER_NOT_REACHABLE: 'Customer unreachable', ADDRESS_ISSUE: 'Address issue', FUTURE_DELIVERY_REQUESTED: 'Later date requested',
  CUSTOMER_REFUSED: 'Customer refused', COD_NOT_READY: 'Cash not ready',
  NEW: 'New', CONTACTED: 'Awaiting reply', COLLECTING: 'Collecting details', AWAITING_CONFIRMATION: 'Awaiting confirmation', EXECUTING: 'Updating courier',
  VERIFYING: 'Verifying', RESOLVED: 'Resolved', NEEDS_REVIEW: 'Needs review', HUMAN_OWNED: 'With a person', OPTED_OUT: 'Opted out', CLOSED_REFUSED: 'Closed',
  reattempt: 'New delivery slot', address: 'Address correction', address_update: 'Address correction', 'payment-mode': 'Prepaid request', prepaid: 'Prepaid request',
  rto: 'Return to sender', opt_out: 'Opt-out', opted_out: 'Opted out', human_review: 'Human review', pending_verification: 'Pending verification', in_progress: 'In progress',
  not_contacted: 'No message yet', simulated_only: 'Simulated message only', no_reply: 'No reply', close_politely: 'Closed politely', redirect: 'Off-topic, redirected', no_promise: 'Discount or refund declined',
  en: 'English', hi: 'Hindi', hinglish: 'Hinglish', ta: 'Tamil', unknown: 'Not known yet',
  uncertain: 'Checking with courier', verified: 'Verified', observed_match: 'Verified by reading', rejected: 'Not applied', pending: 'Awaiting confirmation',
  confirmed: 'Confirmed', superseded: 'Replaced', collecting: 'Collecting details', AI: 'Automation', HUMAN: 'Person',
  not_observed: 'Not observed', no_answer: 'No answer', web_chat: 'Web chat', simulator: 'Simulated outreach', chat: 'Web chat', voice: 'Voice', telegram: 'Telegram', evaluator: 'Evaluator',
}
export const label = (value: string | null | undefined) => !value ? '—' : names[value] ?? value.toLowerCase().replace(/[_-]/g, ' ').replace(/^./, first => first.toUpperCase())
export const slots: Record<string, string> = { morning: 'Morning', afternoon: 'Afternoon', evening: 'Evening' }
