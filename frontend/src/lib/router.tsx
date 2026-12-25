import React, { useCallback, useMemo, useSyncExternalStore } from 'react'

const changed = 'artioq:navigate'
function subscribe(listener: () => void) {
  window.addEventListener('popstate', listener); window.addEventListener(changed, listener)
  return () => { window.removeEventListener('popstate', listener); window.removeEventListener(changed, listener) }
}
const announce = () => window.dispatchEvent(new Event(changed))

export function navigate(to: string, { replace = false } = {}) {
  if (to === location.pathname + location.search + location.hash) return
  const samePage = to.split(/[?#]/)[0] === location.pathname
  history[replace ? 'replaceState' : 'pushState'](null, '', to)
  announce()
  if (!samePage) window.scrollTo(0, 0)
}

export const usePath = () => useSyncExternalStore(subscribe, () => location.pathname)

/** Filters live in the address, so a view can be shared, revisited and reached with Back. */
export function useSearch() {
  const search = useSyncExternalStore(subscribe, () => location.search)
  const params = useMemo(() => new URLSearchParams(search), [search])
  const set = useCallback((values: Record<string, string | null>, push = false) => {
    const next = new URLSearchParams(location.search)
    for (const [key, value] of Object.entries(values)) value ? next.set(key, value) : next.delete(key)
    const text = next.toString()
    navigate(location.pathname + (text ? '?' + text : ''), { replace: !push })
  }, [])
  return [params, set] as const
}

export function Link({ to, onClick, ...props }: { to: string } & React.AnchorHTMLAttributes<HTMLAnchorElement>) {
  return <a href={to} {...props} onClick={event => {
    onClick?.(event)
    if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button) return
    event.preventDefault(); navigate(to)
  }} />
}
