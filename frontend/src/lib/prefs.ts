import { useCallback, useEffect, useState } from 'react'

function read(key: string) { try { return localStorage.getItem(key) } catch { return null } }

export function usePreference(key: string, initial: string) {
  const [value, setValue] = useState(() => read('artioq:' + key) ?? initial)
  const save = useCallback((next: string) => { setValue(next); try { localStorage.setItem('artioq:' + key, next) } catch { /* Private browsing keeps it for this visit only. */ } }, [key])
  return [value, save] as const
}

export function applyTheme(theme = read('artioq:theme') ?? 'dark') { document.documentElement.dataset.theme = theme }

export function useTheme() {
  const [theme, setTheme] = usePreference('theme', 'dark')
  useEffect(() => applyTheme(theme), [theme])
  return [theme, () => setTheme(theme === 'dark' ? 'light' : 'dark')] as const
}

export function useDebounced<T>(value: T, delay = 250) {
  const [settled, setSettled] = useState(value)
  useEffect(() => { const timer = setTimeout(() => setSettled(value), delay); return () => clearTimeout(timer) }, [value, delay])
  return settled
}

export function useTitle(title: string) { useEffect(() => { document.title = title + ' · Artioq' }, [title]) }
