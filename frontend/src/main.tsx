import React, { useState } from 'react'
import { createRoot } from 'react-dom/client'
import './style.css'
import './operations.css'
import { RecoveryChat } from './recovery'

import { Operations } from './operations'
function App() {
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
  return <Operations token={token} signOut={() => { sessionStorage.removeItem('artioq_token'); setToken('') }} />
}
createRoot(document.getElementById('root')!).render(location.pathname === '/recovery' ? <RecoveryChat /> : <App />)
