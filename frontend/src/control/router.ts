import { useEffect, useState } from 'react'

const CHANGE = 'datenstream:navigation'

/** Kleiner Router für /control/: Adressen bleiben teil- und neu ladbar. */
export function navigate(href: string, replace = false) {
  if (replace) window.history.replaceState(null, '', href)
  else window.history.pushState(null, '', href)
  window.dispatchEvent(new Event(CHANGE))
}

export function useLocation(): { path: string; query: URLSearchParams } {
  const [href, setHref] = useState(() => window.location.pathname + window.location.search)
  useEffect(() => {
    const update = () => {
      setHref(window.location.pathname + window.location.search)
    }
    window.addEventListener('popstate', update)
    window.addEventListener(CHANGE, update)
    return () => {
      window.removeEventListener('popstate', update)
      window.removeEventListener(CHANGE, update)
    }
  }, [])
  const url = new URL(href, window.location.origin)
  return { path: url.pathname.replace(/\/*$/, '/'), query: url.searchParams }
}
