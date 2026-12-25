import { ArrowRight, Loader2 } from 'lucide-react'
import React, { useEffect, useState } from 'react'
import { ApiError, request, session } from '../lib/api'
import { useTitle } from '../lib/prefs'
import { Link, navigate, useSearch } from '../lib/router'
import { Logo } from '../ui/logo'
import { Notice } from '../ui/kit'

function useEntry(path: string) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [slow, setSlow] = useState(false)
  useEffect(() => { if (!busy) { setSlow(false); return } const timer = setTimeout(() => setSlow(true), 6000); return () => clearTimeout(timer) }, [busy])
  async function enter(body: object) {
    setBusy(true); setError('')
    try { session.end(); const data = await request<{ access_token: string }>(path, { body }); session.start(data.access_token, path.includes('/demo/')); navigate('/app', { replace: true }) }
    catch (failure) { const { status, message } = failure as ApiError; setError(status === 401 ? 'That email and password do not match.' : status === 422 ? 'Enter a complete email address, or leave it empty.' : message); setBusy(false) }
  }
  return { error, busy, slow, enter }
}
const Waking = () => <Notice>The free server is waking up. This can take up to a minute.</Notice>

export function SignIn() {
  useTitle('Sign in')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const { error, busy, slow, enter } = useEntry('/api/v1/auth/login')
  return <main className="gate"><div className="card gate-card"><Link to="/" aria-label="Artioq home"><Logo size={34} /></Link><div><h1>Operations sign in</h1><p className="muted">For authorized staff.</p></div>
    <form onSubmit={event => { event.preventDefault(); enter({ email, password }) }}>
      <label className="field">Email<input type="email" autoComplete="username" required value={email} onChange={event => setEmail(event.target.value)} /></label>
      <label className="field">Password<input type="password" autoComplete="current-password" required value={password} onChange={event => setPassword(event.target.value)} /></label>
      {error && <Notice tone="bad">{error}</Notice>}{slow && <Waking />}
      <button className="button primary large" disabled={busy}>{busy && <Loader2 size={17} className="spin" aria-hidden />}{busy ? 'Signing in' : 'Sign in'}</button></form>
    <p className="gate-foot">Evaluating Artioq? <Link to="/start">Open the guest demo</Link>. No account needed.</p></div></main>
}

export function Start() {
  useTitle('Explore the demo')
  const [params] = useSearch()
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const { error, busy, slow, enter } = useEntry('/api/v1/demo/session')
  return <main className="gate"><div className="card gate-card"><Link to="/" aria-label="Artioq home"><Logo size={34} /></Link>
    <div><h1>Explore Artioq</h1><p className="muted">You get a private workspace with synthetic shipments. Play the customer, take over as an operator, and see each courier change being verified.</p></div>
    {params.get('expired') && <Notice tone="warn">Your last demo expired and its data was deleted. Start a new one below.</Notice>}
    <form onSubmit={event => { event.preventDefault(); enter({ name, email }) }}>
      <button className="button primary large" disabled={busy}>{busy ? <><Loader2 size={17} className="spin" aria-hidden />Preparing your workspace</> : <>Continue as guest<ArrowRight size={17} aria-hidden /></>}</button>
      {error && <Notice tone="bad">{error}</Notice>}{slow && <Waking />}
      <details><summary className="small muted" style={{ cursor: 'pointer' }}>Add your name (optional)</summary><div className="stack-small" style={{ marginTop: 12 }}>
        <label className="field">Name<input maxLength={40} autoComplete="name" value={name} onChange={event => setName(event.target.value)} /></label>
        <label className="field">Email<input type="email" maxLength={254} autoComplete="email" value={email} onChange={event => setEmail(event.target.value)} /><small>Not verified, not stored, and never used to sign you in.</small></label></div></details></form>
    <p className="gate-foot">No password or API key. No real courier change or phone call can happen here.<br />Operations staff can <Link to="/signin">sign in</Link>.</p></div></main>
}
