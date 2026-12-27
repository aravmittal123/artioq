import React, { lazy, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import './styles/tokens.css'
import './styles/base.css'
import './styles/app.css'
import { session } from './lib/api'
import { applyTheme } from './lib/prefs'
import { navigate, usePath } from './lib/router'
import { SignIn, Start } from './pages/gate'
import { ErrorBoundary, LoadingSkeleton, ToastProvider } from './ui/kit'

const Landing = lazy(() => import('./pages/landing'))
const Console = lazy(() => import('./pages/shell'))
const RecoveryChat = lazy(() => import('./pages/recovery'))
const Try = lazy(() => import('./pages/try'))

applyTheme()
session.onExpired(() => { const guest = session.guest; session.end(); if (guest && location.pathname === '/try') location.replace('/try?expired=1'); else navigate(guest ? '/start?expired=1' : '/signin', { replace: true }) })

function App() {
  const path = usePath()
  const page = path === '/recovery' ? <RecoveryChat /> : path === '/signin' ? <SignIn /> : path === '/start' ? <Start /> : path === '/try' ? <Try />
    : path.startsWith('/app') ? session.token ? <Console /> : <Start /> : <Landing />
  return <ErrorBoundary resetKey={path}><Suspense fallback={<main className="gate"><div style={{ width: 'min(440px,100%)' }}><LoadingSkeleton /></div></main>}>{page}</Suspense></ErrorBoundary>
}
createRoot(document.getElementById('root')!).render(<ToastProvider><App /></ToastProvider>)
