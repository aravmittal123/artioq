import { Bot, Check, Database, Eye, Hand, MessageCircle, Package, PhoneOff, Truck, User, X } from 'lucide-react'
import React from 'react'
import { Mark } from './logo'

/**
 * Small looping drawings for the evaluation guide. They show the idea of a step and hold no figures or records.
 * The plain styles are the finished picture, so a paused or reduced-motion visit still sees the whole story.
 */
type Kind = 'good' | 'warn' | 'bad' | 'info' | 'brand' | 'neutral'
const after = (seconds: number) => ({ '--d': `${seconds}s` }) as React.CSSProperties
const from = (seconds: number, x: number, y = 0) => ({ '--d': `${seconds}s`, '--x': `${x}px`, '--y': `${y}px` }) as React.CSSProperties
const at = (x: number, y: number) => `translate(${x} ${y})`

function Tag({ x, y, width, tone, children }: { x: number; y: number; width: number; tone: Kind; children: string }) {
  return <g transform={at(x, y)} data-tone={tone}><rect className="tone-soft" width={width} height="22" rx="6" /><text className="tone-text strong" x={width / 2} y="15" textAnchor="middle">{children}</text></g>
}
function Dot({ x, y, tone, icon: Icon, size = 26 }: { x: number; y: number; tone: Kind; icon: typeof Check; size?: number }) {
  return <g data-tone={tone}><circle className="paper" cx={x} cy={y} r={size / 2} /><circle className="tone-soft" cx={x} cy={y} r={size / 2} /><Icon className="tone-line" x={x - size * .27} y={y - size * .27} size={size * .54} /></g>
}

/** Parcels arrive as failed, then each gets a state and a next step. */
function QueueScene() {
  const rows: [Kind, string, string][] = [['neutral', 'New', 'Contact the customer'], ['info', 'Awaiting', 'Wait for a clear yes'], ['good', 'Verified', 'Nothing left to do']]
  return <>{rows.map(([tone, state, next], index) => <g key={state} transform={at(18, 15 + index * 50)}><g className="enter" style={from(index * .35, -36)}>
    <rect className="panel" width="284" height="42" rx="8" /><Package className="ink" x="13" y="12" size={18} />
    <g className="before" style={after(index * .35)}><rect className="line" x="44" y="17" width="96" height="8" rx="4" /><Tag x={214} y={10} width={58} tone="bad">Failed</Tag></g>
    <g className="after" style={after(index * .35)}><text x="44" y="26">{next}</text><Tag x={tone === 'neutral' ? 226 : 202} y={10} width={tone === 'neutral' ? 46 : 70} tone={tone}>{state}</Tag></g>
  </g></g>)}</>
}

/** The parcel opens and its saved steps come out. The last one turns green only after the courier's record is read. */
function ParcelScene() {
  return <>
    <g transform={at(28, 58)}><path className="panel" d="M4 20h72v52a6 6 0 0 1-6 6H10a6 6 0 0 1-6-6z" /><path className="tape" d="M32 20h16v18l-8-6-8 6z" />
      <g className="lid"><rect className="lid-top" x="0" y="6" width="80" height="15" rx="4" /></g></g>
    <path className="track" d="M146 40v96" /><path className="rail" pathLength={1} d="M146 40v96" />
    <g className="enter" style={from(.7, -40, 20)}><Dot x={146} y={36} tone="brand" icon={MessageCircle} /><text x="170" y="40">Customer replied</text></g>
    <g className="enter" style={from(1.3, -40)}><Dot x={146} y={88} tone="brand" icon={Check} /><text x="170" y="92">Customer said yes</text></g>
    <g className="enter" style={from(1.9, -40, -20)}>
      <g className="before" style={after(1.9)}><Dot x={146} y={140} tone="warn" icon={Eye} /><text x="170" y="144">Reading the record</text></g>
      <g className="after" style={after(1.9)}><Dot x={146} y={140} tone="good" icon={Check} /><text x="170" y="144">Verified at courier</text></g></g>
  </>
}

/** Artioq asks each connection. Voice has no line because it is turned off. */
function HealthScene() {
  const parts: [string, typeof Check, number, number][] = [['Courier', Truck, 58, 42], ['Database', Database, 262, 42], ['Web chat', MessageCircle, 58, 122]]
  return <>
    <path className="track" d="M160 82 58 42M160 82 262 42M160 82 58 122" /><path className="track off" d="M160 82 262 122" />
    {parts.map(([name, icon, x, y], index) => <g key={name}><circle className="signal" cx="160" cy="82" r="4.5" style={{ ...after(index * .8), '--x': `${x - 160}px`, '--y': `${y - 82}px` } as React.CSSProperties} />
      <circle className="ping" cx={x} cy={y} r="18" style={after(index * .8)} /><Dot x={x} y={y} tone="brand" icon={icon} size={36} /><text x={x} y={y + 35} textAnchor="middle">{name}</text></g>)}
    <Dot x={262} y={122} tone="neutral" icon={PhoneOff} size={36} /><text className="soft" x="262" y="157" textAnchor="middle">Voice is off</text>
    <circle className="panel strong-edge" cx="160" cy="82" r="27" /><g transform={at(146, 68)}><Mark size={28} /></g>
  </>
}

/** Control moves from automation to a person, who then writes. */
function TakeoverScene() {
  return <>
    <g transform={at(60, 14)}><rect className="panel" width="200" height="32" rx="9" /><rect className="thumb" x="103" y="3" width="94" height="26" rx="7" /><text x="51" y="21" textAnchor="middle">Automation</text><text x="150" y="21" textAnchor="middle">You</text></g>
    <g className="enter" style={from(.2, 0, 10)}><Dot x={30} y={76} tone="neutral" icon={Bot} /><rect className="panel" x="50" y="62" width="112" height="28" rx="9" /><rect className="line" x="62" y="72" width="84" height="8" rx="4" /></g>
    <g className="enter" style={from(1, 0, 10)}><rect className="customer" x="166" y="98" width="136" height="28" rx="9" /><text x="234" y="116" textAnchor="middle">Can I ask a person?</text></g>
    <g className="after" style={after(.8)}><Dot x={30} y={148} tone="info" icon={Hand} /><rect className="operator" x="50" y="134" width="126" height="28" rx="9" /><text x="113" y="152" textAnchor="middle">Yes, I am here.</text></g>
  </>
}

/** The same report as a chart, then as a table. */
function MetricsScene() {
  const bars = [46, 70, 38, 84, 58]
  return <>
    <g transform={at(190, 12)}><rect className="panel" width="112" height="28" rx="8" /><rect className="thumb view" x="3" y="3" width="52" height="22" rx="6" /><text x="29" y="18" textAnchor="middle">Chart</text><text x="84" y="18" textAnchor="middle">Table</text></g>
    <rect className="line" x="18" y="22" width="92" height="8" rx="4" />
    <g className="chart"><path className="track" d="M18 154h284" />{bars.map((height, index) => <rect key={index} className="bar" x={30 + index * 56} y={154 - height} width="34" height={height} rx="4" style={after(index * .12)} />)}
      <path className="trend" pathLength={1} d="M47 98 103 74 159 106 215 60 271 82" /></g>
    <g className="table">{bars.map((width, index) => <g key={index}><path className="track" d={`M18 ${74 + index * 21}h284`} /><rect className="line" x="18" y={59 + index * 21} width={64 + (index % 3) * 22} height="7" rx="3.5" /><rect className="line bright" x={302 - width * .5} y={59 + index * 21} width={width * .5} height="7" rx="3.5" /></g>)}</g>
  </>
}

/** Saved results are sorted by the kind of proof they are. */
function EvidenceScene() {
  const trays: [Kind, string][] = [['good', 'Real courier'], ['brand', 'Simulated'], ['info', 'Local tests']]
  return <>{trays.map(([tone, name], index) => <g key={name} transform={at(14 + index * 100, 0)} data-tone={tone}>
    {[0, 1, 2].map(sheet => <g key={sheet} className="enter" style={from(index * .3 + sheet * .9, 100 - index * 100, -70)}><g transform={at(18 + sheet * 7, 70 - sheet * 17)}><rect className="sheet" width="42" height="54" rx="5" /><path className="tone-line" d="M9 14h24M9 23h16" /></g></g>)}
    <path className="tray" d="M4 92h84v36a8 8 0 0 1-8 8H12a8 8 0 0 1-8-8z" /><path className="tone-soft" d="M4 92h84v36a8 8 0 0 1-8 8H12a8 8 0 0 1-8-8z" /><text className="tone-text strong" x="46" y="156" textAnchor="middle">{name}</text>
  </g>)}</>
}

/** The visitor answers as the customer. The courier here is always simulated. */
function CustomerScene() {
  return <>
    <g className="enter" style={from(0, 0, 10)}><Dot x={30} y={34} tone="neutral" icon={Bot} /><rect className="panel" x="50" y="18" width="176" height="32" rx="9" /><text x="138" y="38" textAnchor="middle">Deliver tomorrow morning?</text></g>
    <g className="enter" style={from(1.1, 0, 10)}><Dot x={290} y={82} tone="brand" icon={User} />
      <g className="before" style={after(1.1)}><rect className="customer" x="210" y="66" width="60" height="32" rx="9" />{[0, 1, 2].map(dot => <circle key={dot} className="typing-dot" cx={229 + dot * 11} cy="82" r="3" style={after(dot * .2)} />)}</g>
      <g className="after" style={after(1.1)}><rect className="customer" x="166" y="66" width="104" height="32" rx="9" /><text x="218" y="86" textAnchor="middle">Yes, go ahead</text></g></g>
    <g className="after" style={after(2.1)}><g transform={at(50, 118)} data-tone="good"><rect className="tone-soft" width="220" height="38" rx="9" /><Check className="tone-line" x="14" y="11" size={16} /><text className="tone-text strong" x="40" y="23">Simulated courier updated</text></g></g>
  </>
}

/** The courier saves the change and its answer is lost. Artioq reads the record instead of sending again. */
function LostScene() {
  return <>
    <path className="track" d="M62 56h196M62 116h196" />
    <circle className="packet send" cx="62" cy="56" r="6" /><circle className="packet answer" cx="258" cy="56" r="6" /><circle className="packet read" cx="62" cy="116" r="6" />
    <g className="lost"><Dot x={160} y={56} tone="warn" icon={X} /><text x="160" y="32" textAnchor="middle">Answer lost</text></g>
    <g className="found"><Dot x={160} y={116} tone="good" icon={Eye} /><text x="160" y="150" textAnchor="middle">Read back: one change, not two</text></g>
    <g><rect className="panel strong-edge" x="16" y="34" width="52" height="104" rx="10" /><g transform={at(28, 64)}><Mark size={28} /></g><text x="42" y="116" textAnchor="middle">Artioq</text></g>
    <g><rect className="panel strong-edge" x="252" y="34" width="52" height="104" rx="10" /><Truck className="ink" x="266" y="66" size={24} /><text x="278" y="116" textAnchor="middle">Courier</text></g>
    <g className="saved"><Dot x={300} y={38} tone="good" icon={Check} size={22} /></g>
  </>
}

const scenes = { queue: QueueScene, parcel: ParcelScene, health: HealthScene, takeover: TakeoverScene, metrics: MetricsScene, evidence: EvidenceScene, customer: CustomerScene, lost: LostScene }
export type SceneName = keyof typeof scenes
export function Scene({ name }: { name: SceneName }) {
  const Drawing = scenes[name]
  return <svg className="scene" data-scene={name} viewBox="0 0 320 172" aria-hidden focusable="false"><Drawing /></svg>
}
