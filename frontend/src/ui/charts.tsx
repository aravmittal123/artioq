import { Table2 } from 'lucide-react'
import React, { useEffect, useRef, useState } from 'react'
import { number, percent } from '../lib/format'
import { Card, EmptyState } from './kit'

type Table = { head: string[]; rows: (string | number)[][] }

/** Every chart has the same numbers available as a table. */
export function ChartCard({ title, description, table, empty, emptyText, children, className }: {
  title: string; description?: React.ReactNode; table: Table; empty?: boolean; emptyText?: string; children: React.ReactNode; className?: string
}) {
  const [asTable, setAsTable] = useState(false)
  return <Card title={title} description={description} className={className} actions={!empty && <button className="button icon compact quiet" aria-pressed={asTable} onClick={() => setAsTable(!asTable)} title={asTable ? 'Show chart' : 'Show as table'}><Table2 size={16} aria-hidden /><span className="sr-only">{asTable ? 'Show chart' : 'Show as table'}: {title}</span></button>}>
    {empty ? <EmptyState title="No data for this range">{emptyText ?? 'Choose a wider date range.'}</EmptyState> : asTable ? <DataTable {...table} /> : children}
  </Card>
}

export function DataTable({ head, rows }: Table) {
  return <div className="table-scroll"><table className="table num"><thead><tr>{head.map((cell, index) => <th key={cell} className={index ? 'right' : ''}>{cell}</th>)}</tr></thead>
    <tbody>{rows.map((row, index) => <tr key={index}>{row.map((cell, column) => <td key={column} className={column ? 'right' : ''}>{typeof cell === 'number' ? number(cell) : cell}</td>)}</tr>)}</tbody></table></div>
}

function useWidth() {
  const ref = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  useEffect(() => {
    if (!ref.current) return
    const observer = new ResizeObserver(([item]) => setWidth(item.contentRect.width))
    observer.observe(ref.current)
    return () => observer.disconnect()
  }, [])
  return [ref, width] as const
}

function scale(max: number) {
  const step = [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000, 10000].find(value => max / value <= 4) ?? Math.ceil(max / 4)
  return { step, top: Math.max(step, Math.ceil(max / step) * step) }
}

export type Series = { key: string; label: string; color: string }

export function TrendChart({ points, series, name }: { points: { label: string; values: Record<string, number> }[]; series: Series[]; name: string }) {
  const [ref, width] = useWidth()
  const [hidden, setHidden] = useState<string[]>([])
  const [active, setActive] = useState<number | null>(null)
  const shown = series.filter(item => !hidden.includes(item.key))
  const height = 236, left = 34, right = 14, top = 12, bottom = 28
  const { step, top: ceiling } = scale(Math.max(1, ...points.flatMap(point => shown.map(item => point.values[item.key]))))
  const x = (index: number) => left + (points.length === 1 ? (width - left - right) / 2 : index * (width - left - right) / (points.length - 1))
  const y = (value: number) => top + (1 - value / ceiling) * (height - top - bottom)
  const every = Math.max(1, Math.ceil(points.length / Math.max(2, Math.floor(width / 76))))
  const move = (event: React.PointerEvent) => {
    const box = event.currentTarget.getBoundingClientRect()
    setActive(Math.max(0, Math.min(points.length - 1, Math.round((event.clientX - box.left - left) / (box.width - left - right) * (points.length - 1)))))
  }
  const key = (event: React.KeyboardEvent) => {
    if (event.key === 'ArrowRight') setActive(Math.min(points.length - 1, (active ?? -1) + 1))
    else if (event.key === 'ArrowLeft') setActive(Math.max(0, (active ?? points.length) - 1))
    else if (event.key === 'Escape') setActive(null)
    else return
    event.preventDefault()
  }
  const point = active === null ? null : points[active]
  return <div>
    <div className="legend">{series.map(item => <button key={item.key} type="button" aria-pressed={!hidden.includes(item.key)}
      onClick={() => setHidden(list => list.includes(item.key) ? list.filter(value => value !== item.key) : list.length < series.length - 1 ? [...list, item.key] : list)}>
      <i style={{ background: item.color }} />{item.label}</button>)}</div>
    <div ref={ref} className="plot" style={{ height }}>
      {width > 0 && <svg width={width} height={height} role="img" tabIndex={0} aria-label={`${name}. Use the arrow keys to read each day, or show it as a table.`} onPointerMove={move} onPointerLeave={() => setActive(null)} onKeyDown={key} onBlur={() => setActive(null)}>
        {Array.from({ length: Math.round(ceiling / step) + 1 }, (_, index) => index * step).map(value => <g key={value}><line x1={left} x2={width - right} y1={y(value)} y2={y(value)} className="grid-line" /><text x={left - 8} y={y(value) + 4} textAnchor="end">{number(value)}</text></g>)}
        {points.map((item, index) => index % every === 0 && <text key={item.label} x={x(index)} y={height - 8} textAnchor={index === 0 ? 'start' : x(index) > width - 34 ? 'end' : 'middle'}>{item.label}</text>)}
        {shown.map((item, order) => { const line = points.map((value, index) => `${index ? 'L' : 'M'}${x(index)} ${y(value.values[item.key])}`).join('')
          return <g key={item.key}>{order === 0 && points.length > 1 && <path d={`${line}L${x(points.length - 1)} ${y(0)}L${x(0)} ${y(0)}Z`} fill={item.color} opacity=".1" />}
            {points.length === 1 ? <circle cx={x(0)} cy={y(points[0].values[item.key])} r="4" fill={item.color} /> : <path className="trend-line" pathLength={1} d={line} fill="none" stroke={item.color} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />}</g> })}
        {active !== null && <g><line x1={x(active)} x2={x(active)} y1={top} y2={height - bottom} className="cross-line" />{shown.map(item => <circle key={item.key} cx={x(active)} cy={y(points[active].values[item.key])} r="4.5" fill={item.color} stroke="var(--surface)" strokeWidth="2" />)}</g>}
      </svg>}
      {point && <div className="plot-tip" role="status" style={{ left: Math.min(Math.max(x(active!), 86), Math.max(86, width - 86)) }}><strong>{point.label}</strong>{shown.map(item => <span key={item.key}><i style={{ background: item.color }} />{item.label}<b className="num">{number(point.values[item.key])}</b></span>)}</div>}
    </div>
  </div>
}

export type Bar = { key: string; label: string; value: number; note?: string; shown?: [string, string]; color?: string; onSelect?: () => void }

/** Ranked bars with a count, a share and an optional drill-down. */
export function BarList({ items, total, name, unit, scale = 'largest' }: { items: Bar[]; total: number; name: string; unit: string; scale?: 'largest' | 'share' }) {
  const max = scale === 'share' ? total : Math.max(1, ...items.map(item => item.value))
  return <ul className="bars" aria-label={name}>{items.map(item => {
    const content = <><span className="bar-text"><span className="clip">{item.label}</span><span className="num"><b>{item.shown?.[0] ?? number(item.value)}</b><small>{item.shown?.[1] ?? percent(item.value, total)}</small></span></span>
      <span className="bar-track"><span style={{ width: `${Math.max(item.value ? 1.5 : 0, 100 * item.value / max)}%`, background: item.color ?? 'var(--chart-1)' }} /></span>
      <span className="bar-tip">{item.note ?? `${number(item.value)} of ${number(total)} ${unit}`}</span></>
    return <li key={item.key}>{item.onSelect ? <button type="button" onClick={item.onSelect}>{content}<span className="sr-only">. Open these in the queue.</span></button> : <div tabIndex={0}>{content}</div>}</li>
  })}</ul>
}

export function Funnel({ steps }: { steps: { key: string; label: string; value: number; hint: string }[] }) {
  const first = steps[0]?.value || 1
  return <ol className="funnel">{steps.map((step, index) => { const previous = steps[index - 1]
    return <li key={step.key} title={step.hint}><span className="funnel-label">{step.label}</span>
      <span className="funnel-track"><span style={{ width: `${Math.max(step.value ? 1.5 : 0, 100 * step.value / first)}%` }} /></span>
      <span className="funnel-value num"><b>{number(step.value)}</b><small>{!previous ? 'All parcels' : previous.value ? `${percent(step.value, previous.value)} of previous` : 'None to count'}</small></span></li> })}</ol>
}

/** Part-to-whole with a gap between parts and a labelled legend. */
export function ShareBar({ items, name }: { items: Bar[]; name: string }) {
  const total = items.reduce((sum, item) => sum + item.value, 0)
  const [active, setActive] = useState<string | null>(null)
  return <div className="share"><div className="share-bar" role="img" aria-label={`${name}: ${items.map(item => `${item.label} ${item.value}`).join(', ')}`}>
    {items.filter(item => item.value).map(item => <span key={item.key} style={{ flexGrow: item.value, background: item.color, opacity: active && active !== item.key ? .3 : 1 }} onPointerEnter={() => setActive(item.key)} onPointerLeave={() => setActive(null)} />)}</div>
    <ul>{items.map(item => <li key={item.key} onPointerEnter={() => setActive(item.key)} onPointerLeave={() => setActive(null)}><i style={{ background: item.color }} /><span>{item.label}</span><b className="num">{number(item.value)}</b><small className="num">{percent(item.value, total)}</small></li>)}</ul></div>
}
