export type Role = 'admin' | 'operator' | 'guest'
export type Identity = { id: string; email: string | null; guest: { name: string; expires_at: string } | null; memberships: { tenant_id: string; role: Role }[] }
export type Totals = {
  events: number; shipments: number; messaged: number; simulated: number; contacted: number; responded: number; confirmed: number; verified: number; resolved: number
  rescued: number; attention: number; verified_updates: number; median_minutes: number | null; rescue_rate: number | null; cost_per_rescue_paise: number | null
}
export type Group = { name: string; events: number; shipments: number; simulated: number; contacted: number; rescued: number; attention: number }
export type Report = {
  totals: Totals; previous: Totals | null; reasons: Group[]; brands: Group[]; languages: Group[]; outcomes: Record<string, number>
  days: { day: string; events: number; contacted: number; verified: number }[]
  now: { awaiting_reply: number; simulated: number; review: number; uncertain: number; overdue: number; not_contacted: number }
  potential_savings_rupees: [number, number] | null; synced_at: string | null; first_event: string | null; generated_at: string
}
export type Row = {
  event_id: string; shipment_id: string; awb: string; brand: string | null; reason: string; occurred_at: string; attempt: number
  payment_mode: string | null; conversation_id: string | null; state: string; owner: string | null; language: string | null; verified: boolean; attention: boolean; uncertain: boolean; simulated?: boolean
}
export type Message = { id: string; actor: string; channel: string; text: string; at: string; delivery?: string | null }
export type JourneyEvent = { type: string; at: string; actor: string; source: string; data: Record<string, string | number | null> }
export type Stage = { key: string; status: 'done' | 'current' | 'waiting' | 'stopped' | 'verified' | 'uncertain' | 'failed' | 'review' }
export type Case = Row & {
  shipment_status: string; opted_out: boolean; has_older_messages: boolean; messages: Message[]
  proposal: { id: string; action: string; confirmation: string; operation: string | null; created_at: string | null; details: Record<string, string | null> } | null
  timeline: JourneyEvent[]; stages: Stage[]; checks: { key: string; passed: boolean | null }[]; human_requested: boolean; played: boolean; web_test: boolean
  courier: 'sandbox' | 'simulated' | null
  telegram: { status: 'waiting' | 'connected' | 'closed' | 'expired'; tester: string | null; connected_at: string | null; expires_at: string } | null
  simulated_courier: { changes_received: number; answering: boolean; status: string; payment_mode: string | null; next_attempt: { date: string; slot: string } | null; opted_out: boolean } | null
}
export type InboxItem = {
  event_id: string; conversation_id: string; awb: string; brand: string | null; reason: string; state: string; owner: string
  language: string; last_actor: string | null; last_text: string | null; last_at: string; attention: boolean; uncertain: boolean; simulated: boolean; channel: string
}
export type Component = { state: string; observed_at?: string | null }
export type CourierReport = {
  state: string; last_batch_success: string | null; last_batch_failure: string | null; last_completed_scan: string | null; next_page: number | null
  requests: number | null; retries: number | null; rate_limited: number | null; server_errors: number | null; average_latency_ms: number | null
}
export type SystemStatus = { revision: string; environment: string; courier: CourierReport } & Record<
  'database' | 'jobs' | 'ai' | 'web_chat' | 'telegram' | 'voice' | 'outreach' | 'evaluator_api' | 'guest_demo', Component>
export type TelegramStatus = { state: 'disabled' | 'incomplete' | 'configured'; missing: string[]; bot: string | null; testers: string[]; linked: boolean }
export type Policy = { version: number; default_language: string; languages: string[]; actions: string[]; allow_voice: boolean; tone: string }
export type Brand = { id: string; name: string; shipments: number; policy: Policy }
export type Suite = {
  id: string; group: string; title: string; mode: 'live' | 'simulated' | 'local'; environment: string; cases: number | null; passed: number | null
  failed: number | null; skipped: number | null; at: string | null; revision: string | null; note: string; document: string
}
export type Speed = {
  title: string; environment: string; at: string; revision: string; note: string
  rows: { name: string; samples: number; median_ms: number; p95_ms?: number; max_ms?: number }[]
}
export type Evidence = {
  generated_at: string; revision: string; suites: Suite[]; earlier: Suite[]; limitations: string[]
  observed: {
    courier_reads: { at: string; reads: number; first_try: number; recovered: number; failed: number; attempts: number; server_errors: number; note: string }
    nvidia: { at: string; revision: string; note: string }
  }
  telegram: { at: string; revision: string; note: string; checks: { name: string; proof: 'genuine' | 'local' | 'owner' | 'missing' | 'not_run'; result: string; detail: string }[] }
  performance: { local: Speed[]; hosted: Speed[] }
  pilot: {
    conversations: number; events: number; matched: number; details: { matched: number; annotated: number }; intents: { matched: number; labelled: number }
    languages: { name: string; cases: number; matched: number }[]; outcomes: { name: string; cases: number; matched: number }[]
    safety: { name: string; expected: string; observed: number; of: number | null }[]
    speed: { name: string; samples: number; median_ms: number; p95_ms: number }[]
  }
}
