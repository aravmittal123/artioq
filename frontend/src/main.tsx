import React, { useState } from 'react'
import { createRoot } from 'react-dom/client'
import './style.css'
import { RecoveryChat } from './recovery'

const pages = ['Overview', 'NDR Queue', 'Conversations', 'Analytics', 'Settings']
function App() {
  const [page, setPage] = useState('Overview')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [token, setToken] = useState(sessionStorage.getItem('artioq_token') || '')
  const [error, setError] = useState('')
  async function login(e: React.FormEvent) {
    e.preventDefault(); setError('')
    try {
      const response = await fetch('/api/v1/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email, password }) })
      if (!response.ok) throw new Error('Invalid credentials')
      const data = await response.json(); sessionStorage.setItem('artioq_token', data.access_token); setToken(data.access_token)
    } catch { setError('Sign in failed. Check your credentials and connection.') }
  }
  if (!token) return <main className="login"><div className="login-card"><img src="/artioq-logo.png" alt="Artioq Smart Logistics"/><h1>Operations sign in</h1><p>Secure access to the Artioq workspace.</p><form onSubmit={login}><label>Email<input type="email" value={email} onChange={e => setEmail(e.target.value)} required/></label><label>Password<input type="password" value={password} onChange={e => setPassword(e.target.value)} required/></label>{error && <p role="alert" className="error">{error}</p>}<button type="submit">Sign in</button></form></div></main>
  return <div className="app"><aside><img src="/artioq-logo.png" alt="Artioq Smart Logistics"/><nav>{pages.map(item => <button className={page === item ? 'active' : ''} key={item} onClick={() => setPage(item)}>{item}</button>)}</nav><div className="aside-foot">Phase 1 foundation</div></aside><main><header><div><span className="eyebrow">ARTIOQ / OPERATIONS</span><h1>{page}</h1><p>Delivery recovery workspace</p></div><button className="signout" onClick={() => {sessionStorage.removeItem('artioq_token'); setToken('')}}>Sign out</button></header>{page === 'Overview' ? <><section className="cards">{['Active NDRs','Contacted','Resolved','Recovery rate'].map(label => <article key={label}><span>{label}</span><strong>—</strong><small>Awaiting verified data</small></article>)}</section><section className="panel"><h2>Recent delivery exceptions</h2><div className="empty">No shipments loaded. TMS integration begins in Phase 2.</div></section></> : <section className="panel"><h2>{page}</h2><div className="empty">This workspace is scheduled for a later phase. No sample data is shown.</div></section>}</main></div>
}
createRoot(document.getElementById('root')!).render(location.pathname === '/recovery' ? <RecoveryChat /> : <App />)
